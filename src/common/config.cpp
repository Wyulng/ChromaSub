#include "config.hpp"

#include "json.hpp"
#include "kanji.hpp"

#include <algorithm>
#include <cmath>
#include <fstream>
#include <sstream>
#include <sys/stat.h>

#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#include <direct.h>
#else
#include <cstdlib>
#include <unistd.h>
#endif

namespace chromasub {
namespace {

float clampf(float v, float lo, float hi) {
    return std::max(lo, std::min(hi, v));
}

bool as_bool(const JsonValue* v, bool fallback) {
    if (!v) return fallback;
    if (v->type == JsonType::Bool) return v->boolean;
    if (v->type == JsonType::Number) return v->number != 0.0;
    if (v->type == JsonType::String) {
        return v->str == "true" || v->str == "1" || v->str == "yes";
    }
    return fallback;
}

double as_number(const JsonValue* v, double fallback) {
    if (!v) return fallback;
    if (v->type == JsonType::Number) return v->number;
    if (v->type == JsonType::String) {
        try {
            return std::stod(v->str);
        } catch (...) {
            return fallback;
        }
    }
    return fallback;
}

#ifdef _WIN32
void mkdir_p(const std::string& path) {
    _mkdir(path.c_str());
}
#else
void mkdir_p(const std::string& path) {
    mkdir(path.c_str(), 0755);
}
#endif

std::string tjs_escape(const std::string& s) {
    std::string out;
    for (unsigned char c : s) {
        if (c == '\\' || c == '"') {
            out.push_back('\\');
            out.push_back(static_cast<char>(c));
        } else if (c == '\n') {
            out += "\\n";
        } else {
            out.push_back(static_cast<char>(c));
        }
    }
    return out;
}

}  // namespace

Config default_config() { return Config{}; }

bool parse_config_json(const std::string& text, Config& out, std::string& error) {
    out = default_config();
    if (text.empty()) return true;
    JsonValue root;
    if (!parse_json(text, root, error)) return false;
    if (root.type != JsonType::Object) {
        error = "config root must be an object";
        return false;
    }
    out.enabled = as_bool(root.get("enabled"), true);
    out.outline_strength = clampf(float(as_number(root.get("outlineStrength"), 1.0)), 0.25f, 3.0f);
    out.glow_strength = clampf(float(as_number(root.get("glowStrength"), 0.35)), 0.0f, 1.0f);
    out.font_size = int(std::lround(as_number(root.get("fontSize"), 0.0)));
    if (out.font_size < 0) out.font_size = 0;
    if (out.font_size > 72) out.font_size = 72;
    out.main_lang_font_scale = clampf(float(as_number(root.get("mainLangFontScale"), 1.12)), 0.70f, 1.80f);
    out.sub_lang_font_scale = clampf(float(as_number(root.get("subLangFontScale"), 1.18)), 0.70f, 1.80f);
    out.speaker_font_scale = clampf(float(as_number(root.get("speakerFontScale"), 1.16)), 0.70f, 1.80f);

    const JsonValue* overrides = root.get("colorOverrides");
    if (!overrides) overrides = root.get("overrides");
    if (overrides && overrides->type == JsonType::Object) {
        for (const auto& kv : overrides->object) {
            if (kv.second.type != JsonType::String) continue;
            Rgb rgb;
            if (!hex_to_rgb(kv.second.str, rgb)) continue;
            std::string key = normalize_speaker_key(kv.first);
            if (key.empty()) continue;
            out.color_overrides[key] = rgb_to_hex(rgb);
        }
    }
    return true;
}

std::string config_to_json(const Config& cfg) {
    std::ostringstream oss;
    oss << "{\n";
    oss << "  \"enabled\": " << (cfg.enabled ? "true" : "false") << ",\n";
    oss << "  \"outlineStrength\": " << cfg.outline_strength << ",\n";
    oss << "  \"glowStrength\": " << cfg.glow_strength << ",\n";
    oss << "  \"fontSize\": " << cfg.font_size << ",\n";
    oss << "  \"mainLangFontScale\": " << cfg.main_lang_font_scale << ",\n";
    oss << "  \"subLangFontScale\": " << cfg.sub_lang_font_scale << ",\n";
    oss << "  \"speakerFontScale\": " << cfg.speaker_font_scale << ",\n";
    oss << "  \"colorOverrides\": {";
    bool first = true;
    for (const auto& kv : cfg.color_overrides) {
        if (!first) oss << ",";
        first = false;
        oss << "\n    " << json_escape(kv.first) << ": " << json_escape(kv.second);
    }
    if (!cfg.color_overrides.empty()) oss << "\n  ";
    oss << "}\n}\n";
    return oss.str();
}

std::string config_to_tjs_literal(const Config& cfg) {
    std::ostringstream oss;
    oss << "%[";
    oss << "enabled:" << (cfg.enabled ? "true" : "false") << ",";
    oss << "outlineStrength:" << cfg.outline_strength << ",";
    oss << "glowStrength:" << cfg.glow_strength << ",";
    oss << "fontSize:" << cfg.font_size << ",";
    oss << "mainLangFontScale:" << cfg.main_lang_font_scale << ",";
    oss << "subLangFontScale:" << cfg.sub_lang_font_scale << ",";
    oss << "speakerFontScale:" << cfg.speaker_font_scale << ",";
    oss << "colorOverrides:%[";
    bool first = true;
    for (const auto& kv : cfg.color_overrides) {
        if (!first) oss << ",";
        first = false;
        oss << "\"" << tjs_escape(kv.first) << "\"=>\"" << tjs_escape(kv.second) << "\"";
    }
    oss << "]";
    oss << "]";
    return oss.str();
}

std::string user_data_dir() {
#ifdef _WIN32
    char buf[MAX_PATH] = {};
    DWORD n = GetEnvironmentVariableA("APPDATA", buf, MAX_PATH);
    std::string base = (n > 0 && n < MAX_PATH) ? std::string(buf) : std::string(".");
    std::string dir = base + "\\ChromaSub";
    mkdir_p(dir);
    return dir;
#else
    const char* home = std::getenv("HOME");
    std::string dir = std::string(home ? home : ".") + "/.chromasub";
    mkdir_p(dir);
    return dir;
#endif
}

std::string config_path() {
#ifdef _WIN32
    return user_data_dir() + "\\config.json";
#else
    return user_data_dir() + "/config.json";
#endif
}

std::string log_path() {
#ifdef _WIN32
    return user_data_dir() + "\\plugin.log";
#else
    return user_data_dir() + "/plugin.log";
#endif
}

bool load_config_file(const std::string& path, Config& out, std::string& error) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        out = default_config();
        error = "missing";
        return false;
    }
    std::ostringstream ss;
    ss << in.rdbuf();
    return parse_config_json(ss.str(), out, error);
}

bool save_config_file(const std::string& path, const Config& cfg, std::string& error) {
    std::ofstream out(path, std::ios::binary);
    if (!out) {
        error = "cannot write config";
        return false;
    }
    out << config_to_json(cfg);
    return true;
}

bool ensure_default_config(const std::string& path) {
    std::ifstream in(path);
    if (in) return true;
    std::string err;
    return save_config_file(path, default_config(), err);
}

}  // namespace chromasub
