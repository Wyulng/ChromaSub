#include "diag.hpp"

#include <algorithm>
#include <cctype>
#include <sstream>

namespace chromasub {

bool layer_needs_capture(int image_width, int image_height) {
    return image_width < 4 || image_height < 4;
}

std::string win_path_to_storage(const std::string& path) {
    std::string s = path;
    for (char& c : s) {
        if (c == '\\') c = '/';
    }
    if (s.size() >= 2 && s[1] == ':') {
        char drive = static_cast<char>(std::tolower(static_cast<unsigned char>(s[0])));
        s = std::string("file://./") + drive + s.substr(2);
    } else if (s.rfind("file://", 0) != 0) {
        s = std::string("file://./") + s;
    }
    return s;
}

std::string format_drawname_log(const std::string& speaker, const std::string& key, bool narration) {
    std::ostringstream oss;
    oss << "drawName speaker=\"" << speaker << "\" key=\"" << key << "\" narration="
        << (narration ? "true" : "false");
    return oss.str();
}

std::string format_palette_log(const std::string& speaker,
                               const std::string& hair_hex,
                               const std::string& outline_hex,
                               const std::string& glow_hex,
                               const std::string& reason) {
    std::ostringstream oss;
    oss << "palette speaker=\"" << speaker << "\" hair=" << hair_hex << " outline=" << outline_hex
        << " glow=" << glow_hex << " reason=" << reason;
    return oss.str();
}

void composite_child_rgba(std::vector<Rgba>& dst,
                          int dst_w,
                          int dst_h,
                          const std::vector<Rgba>& child,
                          int child_w,
                          int child_h,
                          int dst_x,
                          int dst_y) {
    if (dst_w <= 0 || dst_h <= 0 || child_w <= 0 || child_h <= 0) return;
    if ((int)dst.size() < dst_w * dst_h || (int)child.size() < child_w * child_h) return;
    for (int y = 0; y < child_h; ++y) {
        int dy = dst_y + y;
        if (dy < 0 || dy >= dst_h) continue;
        for (int x = 0; x < child_w; ++x) {
            int dx = dst_x + x;
            if (dx < 0 || dx >= dst_w) continue;
            const Rgba& src = child[y * child_w + x];
            if (src.a < 24) continue;
            dst[dy * dst_w + dx] = src;
        }
    }
}

}  // namespace chromasub
