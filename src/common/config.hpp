#pragma once

#include "color.hpp"

#include <map>
#include <string>

namespace chromasub {

struct Config {
    bool enabled = true;
    float outline_strength = 1.0f;
    float glow_strength = 0.35f;
    int font_size = 0;
    float main_lang_font_scale = 1.12f;
    float sub_lang_font_scale = 1.18f;
    float speaker_font_scale = 1.16f;
    std::map<std::string, std::string> color_overrides;  // normalized key -> #RRGGBB
};

Config default_config();
bool parse_config_json(const std::string& text, Config& out, std::string& error);
std::string config_to_json(const Config& cfg);
std::string config_to_tjs_literal(const Config& cfg);

// Resolve %APPDATA%\ChromaSub on Windows; $HOME/.chromasub elsewhere.
std::string user_data_dir();
std::string config_path();
std::string log_path();

bool load_config_file(const std::string& path, Config& out, std::string& error);
bool save_config_file(const std::string& path, const Config& cfg, std::string& error);
bool ensure_default_config(const std::string& path);

}  // namespace chromasub
