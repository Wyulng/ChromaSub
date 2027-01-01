#pragma once

#include "color.hpp"

#include <string>

namespace chromasub {

// True when a Kirikiri layer's own bitmap is too small to sample (EnvGraphicLayer
// nodes such as L[恵凪] / L[face] are typically 1x1; artwork lives in children).
bool layer_needs_capture(int image_width, int image_height);

// Convert a Win32 path (C:\Users\...) to a Kirikiri storage name (file://./c/Users/...).
std::string win_path_to_storage(const std::string& path);

std::string format_drawname_log(const std::string& speaker, const std::string& key, bool narration);
std::string format_palette_log(const std::string& speaker,
                               const std::string& hair_hex,
                               const std::string& outline_hex,
                               const std::string& glow_hex,
                               const std::string& reason);

// Composite a parent 1x1 layer from a child bitmap (unit-test stand-in for piledCopy).
void composite_child_rgba(std::vector<Rgba>& dst,
                          int dst_w,
                          int dst_h,
                          const std::vector<Rgba>& child,
                          int child_w,
                          int child_h,
                          int dst_x,
                          int dst_y);

}  // namespace chromasub
