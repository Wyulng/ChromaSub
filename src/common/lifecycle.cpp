#include "lifecycle.hpp"

namespace chromasub {

const char* phase_name(PluginPhase phase) {
    switch (phase) {
        case PluginPhase::Idle: return "idle";
        case PluginPhase::Starting: return "starting";
        case PluginPhase::Ready: return "ready";
        case PluginPhase::Executing: return "executing";
        case PluginPhase::Unloading: return "unloading";
        case PluginPhase::Stopped: return "stopped";
    }
    return "unknown";
}

bool PluginLifecycle::begin_start() {
    if (phase == PluginPhase::Ready || phase == PluginPhase::Starting || phase == PluginPhase::Executing) {
        return true;  // already attached: idempotent
    }
    if (phase == PluginPhase::Unloading) return false;
    phase = PluginPhase::Starting;
    return true;
}

bool PluginLifecycle::mark_ready() {
    if (phase == PluginPhase::Ready) return true;
    if (phase != PluginPhase::Starting && phase != PluginPhase::Executing) return false;
    phase = PluginPhase::Ready;
    return true;
}

bool PluginLifecycle::begin_execute() {
    if (phase != PluginPhase::Ready && phase != PluginPhase::Starting) return false;
    phase = PluginPhase::Executing;
    return true;
}

bool PluginLifecycle::end_execute() {
    if (phase != PluginPhase::Executing) return false;
    phase = PluginPhase::Ready;
    return true;
}

bool PluginLifecycle::begin_reload() {
    if (phase == PluginPhase::Idle || phase == PluginPhase::Stopped) return false;
    if (phase == PluginPhase::Unloading) return false;
    if (phase == PluginPhase::Executing) return false;  // refuse re-entrant TJS
    if (phase == PluginPhase::Starting) return false;
    if (phase != PluginPhase::Ready) return false;
    phase = PluginPhase::Executing;
    ++reload_count;
    return true;
}

bool PluginLifecycle::end_reload() {
    if (phase != PluginPhase::Executing) return false;
    phase = PluginPhase::Ready;
    return true;
}

bool PluginLifecycle::begin_unload() {
    if (phase == PluginPhase::Idle || phase == PluginPhase::Stopped) {
        phase = PluginPhase::Stopped;
        return true;  // detach when not attached is success
    }
    if (phase == PluginPhase::Unloading) return true;  // repeated --detach
    if (phase == PluginPhase::Executing) return false;
    phase = PluginPhase::Unloading;
    return true;
}

bool PluginLifecycle::end_unload() {
    if (phase == PluginPhase::Stopped) return true;
    if (phase != PluginPhase::Unloading) return false;
    wndproc_owned = false;
    hooks_installed = false;
    phase = PluginPhase::Stopped;
    ++unload_count;
    return true;
}

bool PluginLifecycle::note_subclass() {
    if (wndproc_owned) return true;  // never subclass twice
    wndproc_owned = true;
    ++subclass_count;
    return subclass_count == 1;
}

bool PluginLifecycle::note_hooks_installed() {
    if (hooks_installed) return true;  // never install TJS hooks twice
    hooks_installed = true;
    ++hook_install_count;
    return hook_install_count == 1;
}

bool PluginLifecycle::can_reload() const {
    return phase == PluginPhase::Ready;
}

bool PluginLifecycle::can_unload() const {
    return phase == PluginPhase::Ready || phase == PluginPhase::Idle || phase == PluginPhase::Stopped ||
           phase == PluginPhase::Unloading || phase == PluginPhase::Starting;
}

bool PluginLifecycle::is_ready() const {
    return phase == PluginPhase::Ready;
}

}  // namespace chromasub
