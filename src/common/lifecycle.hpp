#pragma once

namespace chromasub {

// Host-testable attach / reload / detach state machine. The Win32 plugin mirrors
// these transitions so repeated --reload / --detach cannot double-subclass or
// re-enter TJS execution.
enum class PluginPhase {
    Idle = 0,
    Starting,
    Ready,
    Executing,
    Unloading,
    Stopped,
};

struct PluginLifecycle {
    PluginPhase phase = PluginPhase::Idle;
    int subclass_count = 0;
    int hook_install_count = 0;
    int reload_count = 0;
    int unload_count = 0;
    bool wndproc_owned = false;
    bool hooks_installed = false;

    bool begin_start();
    bool mark_ready();
    bool begin_execute();
    bool end_execute();
    bool begin_reload();
    bool end_reload();
    bool begin_unload();
    bool end_unload();
    bool note_subclass();
    bool note_hooks_installed();

    bool can_reload() const;
    bool can_unload() const;
    bool is_ready() const;
};

const char* phase_name(PluginPhase phase);

}  // namespace chromasub
