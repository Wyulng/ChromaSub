#include "color.hpp"

#include <algorithm>
#include <cmath>
#include <map>
#include <sstream>
#include <iomanip>

namespace chromasub {
namespace {

constexpr Rgb kWhite{255, 255, 255};

float clampf(float v, float lo, float hi) {
    return std::max(lo, std::min(hi, v));
}

int clampi(int v, int lo, int hi) {
    return std::max(lo, std::min(hi, v));
}

struct HsvPix {
    float h = 0, s = 0, v = 0, lum = 0;
    Rgb rgb;
};

void rgb_to_hsv_f(float r, float g, float b, float& h, float& s, float& v) {
    // Match Python colorsys.rgb_to_hsv (inputs in 0..1, hue in 0..1).
    float maxc = std::max(r, std::max(g, b));
    float minc = std::min(r, std::min(g, b));
    v = maxc;
    if (minc == maxc) {
        h = 0.0f;
        s = 0.0f;
        return;
    }
    s = (maxc - minc) / maxc;
    float rc = (maxc - r) / (maxc - minc);
    float gc = (maxc - g) / (maxc - minc);
    float bc = (maxc - b) / (maxc - minc);
    if (r == maxc) {
        h = bc - gc;
    } else if (g == maxc) {
        h = 2.0f + rc - bc;
    } else {
        h = 4.0f + gc - rc;
    }
    h = std::fmod(h / 6.0f, 1.0f);
    if (h < 0) h += 1.0f;
}

bool is_skin(const Rgb& rgb, float h_deg, float s, float v) {
    return (h_deg >= 8.0f) && (h_deg <= 45.0f) && (s >= 0.10f) && (s <= 0.58f) &&
           (v >= 0.50f) && (rgb.r > rgb.g) && (rgb.g >= rgb.b - 2) &&
           ((rgb.r - rgb.g) < 55) && ((rgb.g - rgb.b) > 4);
}

struct RegionStats {
    std::vector<HsvPix> pix;
    std::vector<char> skin;
    std::vector<char> hair;
    std::vector<char> near_black;
    float skin_ratio = 0;
    int hair_pixels = 0;
    float black_ratio = 0;
    float white_ratio = 0;
};

RegionStats analyze_region(const std::vector<Rgb>& crop, const std::vector<char>* opaque) {
    RegionStats st;
    const int n = static_cast<int>(crop.size());
    st.pix.resize(n);
    st.skin.assign(n, 0);
    st.hair.assign(n, 0);
    st.near_black.assign(n, 0);
    int counted = 0;
    int skin_n = 0, hair_n = 0, black_n = 0, white_n = 0;
    for (int i = 0; i < n; ++i) {
        if (opaque && !(*opaque)[i]) continue;
        counted++;
        const Rgb& c = crop[i];
        float h, s, v;
        rgb_to_hsv_f(c.r / 255.0f, c.g / 255.0f, c.b / 255.0f, h, s, v);
        float lum = 0.2126f * c.r + 0.7152f * c.g + 0.0722f * c.b;
        st.pix[i] = HsvPix{h * 360.0f, s, v, lum, c};
        bool near_black = (v < 0.14f) || (lum < 28.0f);
        bool near_white = (v > 0.93f) && (s < 0.18f);
        bool low_sat = s < 0.18f;
        bool skin = is_skin(c, h * 360.0f, s, v);
        st.near_black[i] = near_black ? 1 : 0;
        st.skin[i] = skin ? 1 : 0;
        bool hair = !(near_black || near_white || low_sat || skin);
        st.hair[i] = hair ? 1 : 0;
        if (skin) skin_n++;
        if (hair) hair_n++;
        if (near_black) black_n++;
        if (near_white || ((v > 0.82f) && (s < 0.16f))) white_n++;
    }
    if (counted <= 0) counted = 1;
    st.skin_ratio = float(skin_n) / float(counted);
    st.hair_pixels = hair_n;
    st.black_ratio = float(black_n) / float(counted);
    st.white_ratio = float(white_n) / float(counted);
    return st;
}

void apply_background_mask(const std::vector<Rgb>& crop, int w, int h, RegionStats& st) {
    if (w <= 0 || h <= 0) return;
    int edge_w = std::max(2, std::min(6, w / 18));
    int edge_h = std::max(2, std::min(6, h / 18));
    std::map<int, int> counts;
    auto add = [&](int x, int y) {
        const Rgb& c = crop[y * w + x];
        int key = ((c.r / 16) << 16) | ((c.g / 16) << 8) | (c.b / 16);
        counts[key]++;
    };
    for (int y = 0; y < edge_h; ++y)
        for (int x = 0; x < w; ++x) add(x, y);
    for (int y = h - edge_h; y < h; ++y)
        for (int x = 0; x < w; ++x) add(x, y);
    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < edge_w; ++x) add(x, y);
        for (int x = w - edge_w; x < w; ++x) add(x, y);
    }
    std::vector<std::pair<int, int>> ranked(counts.begin(), counts.end());
    std::sort(ranked.begin(), ranked.end(), [](auto& a, auto& b) { return a.second > b.second; });
    if (ranked.size() > 8) ranked.resize(8);
    std::vector<Rgb> commons;
    for (auto& kv : ranked) {
        int key = kv.first;
        commons.push_back(Rgb{((key >> 16) & 0xff) * 16 + 8, ((key >> 8) & 0xff) * 16 + 8, (key & 0xff) * 16 + 8});
    }
    for (int i = 0; i < w * h; ++i) {
        const Rgb& c = crop[i];
        bool bg = false;
        for (const Rgb& col : commons) {
            float dr = float(c.r - col.r), dg = float(c.g - col.g), db = float(c.b - col.b);
            if (std::sqrt(dr * dr + dg * dg + db * db) < 28.0f) {
                bg = true;
                break;
            }
        }
        if (bg && st.hair[i]) {
            st.hair[i] = 0;
            st.hair_pixels--;
        }
    }
    if (st.hair_pixels < 0) st.hair_pixels = 0;
}

bool looks_like_portrait(const RegionStats& st) {
    return st.skin_ratio >= 0.035f && st.hair_pixels >= 80;
}

bool cluster_hair(const RegionStats& st, Rgb& out) {
    if (st.hair_pixels < 60) return false;
    std::map<int, std::vector<int>> bins;
    for (int i = 0; i < (int)st.hair.size(); ++i) {
        if (!st.hair[i]) continue;
        int bn = int(st.pix[i].h / 15.0f);
        bins[bn].push_back(i);
    }
    float best_score = -1.0f;
    const std::vector<int>* best = nullptr;
    for (auto& kv : bins) {
        if ((int)kv.second.size() < 40) continue;
        float sat_sum = 0, val_sum = 0;
        for (int idx : kv.second) {
            sat_sum += st.pix[idx].s;
            val_sum += st.pix[idx].v;
        }
        float count = float(kv.second.size());
        float score = count * (sat_sum / count);
        score *= 0.55f + 0.45f * (val_sum / count);
        if (score > best_score) {
            best_score = score;
            best = &kv.second;
        }
    }
    if (!best) return false;
    std::vector<int> rs, gs, bs;
    rs.reserve(best->size());
    gs.reserve(best->size());
    bs.reserve(best->size());
    for (int idx : *best) {
        rs.push_back(st.pix[idx].rgb.r);
        gs.push_back(st.pix[idx].rgb.g);
        bs.push_back(st.pix[idx].rgb.b);
    }
    auto median = [](std::vector<int>& v) {
        std::nth_element(v.begin(), v.begin() + v.size() / 2, v.end());
        return v[v.size() / 2];
    };
    out = Rgb{median(rs), median(gs), median(bs)};
    return true;
}

std::string achromatic_reason(const RegionStats& st) {
    if (st.hair_pixels >= 80) return {};
    if (st.skin_ratio < 0.03f) return {};
    int leftover = 0, dark = 0, light = 0;
    for (int i = 0; i < (int)st.pix.size(); ++i) {
        if (st.skin[i]) continue;
        leftover++;
        if (st.pix[i].lum < 55.0f && st.pix[i].s < 0.25f) dark++;
        if (st.pix[i].lum > 185.0f && st.pix[i].s < 0.16f) light++;
    }
    if (leftover < 80) return {};
    float dark_ratio = float(dark) / float(leftover);
    float light_ratio = float(light) / float(leftover);
    if (dark_ratio >= 0.22f) return "black_hair";
    if (light_ratio >= 0.55f && dark_ratio < 0.08f) return "silver_hair";
    return {};
}

std::vector<Rgb> crop_ratio(const std::vector<Rgb>& src, int w, int h,
                            float x0, float y0, float x1, float y1,
                            int& cw, int& ch) {
    int ix0 = clampi(int(std::lround(x0 * w)), 0, std::max(0, w - 1));
    int iy0 = clampi(int(std::lround(y0 * h)), 0, std::max(0, h - 1));
    int ix1 = clampi(int(std::lround(x1 * w)), ix0 + 1, w);
    int iy1 = clampi(int(std::lround(y1 * h)), iy0 + 1, h);
    cw = ix1 - ix0;
    ch = iy1 - iy0;
    std::vector<Rgb> out;
    out.reserve(cw * ch);
    for (int y = iy0; y < iy1; ++y)
        for (int x = ix0; x < ix1; ++x)
            out.push_back(src[y * w + x]);
    return out;
}

SampleResult sample_region(const std::vector<Rgb>& arr, int w, int h,
                           float x0, float y0, float x1, float y1,
                           const char* name) {
    int cw = 0, ch = 0;
    auto crop = crop_ratio(arr, w, h, x0, y0, x1, y1, cw, ch);
    SampleResult r;
    r.region = name;
    if (crop.empty()) return r;
    RegionStats st = analyze_region(crop, nullptr);
    apply_background_mask(crop, cw, ch, st);
    r.hair_pixels = st.hair_pixels;
    r.skin_ratio = st.skin_ratio;
    if (!looks_like_portrait(st)) {
        auto reason = achromatic_reason(st);
        if (!reason.empty()) {
            r.hair = Rgb{0, 0, 0};
            r.fallback = true;
            r.reason = reason;
            return r;
        }
        r.reason = "not_portrait";
        return r;
    }
    Rgb hair;
    if (!cluster_hair(st, hair)) {
        auto reason = achromatic_reason(st);
        r.hair = Rgb{0, 0, 0};
        r.fallback = true;
        r.reason = reason.empty() ? "no_cluster" : reason;
        return r;
    }
    r.hair = hair;
    r.fallback = false;
    r.reason = "ok";
    return r;
}

}  // namespace

float clamp01(float v) { return clampf(v, 0.0f, 1.0f); }

void rgb_to_hsv(const Rgb& rgb, float& h, float& s, float& v) {
    rgb_to_hsv_f(clampi(rgb.r, 0, 255) / 255.0f,
                 clampi(rgb.g, 0, 255) / 255.0f,
                 clampi(rgb.b, 0, 255) / 255.0f, h, s, v);
}

Rgb hsv_to_rgb(float h, float s, float v) {
    h = h - std::floor(h);
    s = clamp01(s);
    v = clamp01(v);
    float r, g, b;
    if (s == 0.0f) {
        r = g = b = v;
    } else {
        float hh = h * 6.0f;
        int i = int(hh);
        float f = hh - float(i);
        float p = v * (1.0f - s);
        float q = v * (1.0f - s * f);
        float t = v * (1.0f - s * (1.0f - f));
        switch (i % 6) {
            case 0: r = v; g = t; b = p; break;
            case 1: r = q; g = v; b = p; break;
            case 2: r = p; g = v; b = t; break;
            case 3: r = p; g = q; b = v; break;
            case 4: r = t; g = p; b = v; break;
            default: r = v; g = p; b = q; break;
        }
    }
    return Rgb{int(std::lround(r * 255.0f)), int(std::lround(g * 255.0f)), int(std::lround(b * 255.0f))};
}

float relative_luminance(const Rgb& rgb) {
    auto chan = [](int c) {
        float x = c / 255.0f;
        return x <= 0.04045f ? x / 12.92f : std::pow((x + 0.055f) / 1.055f, 2.4f);
    };
    return 0.2126f * chan(rgb.r) + 0.7152f * chan(rgb.g) + 0.0722f * chan(rgb.b);
}

float contrast_ratio(const Rgb& a, const Rgb& b) {
    float l1 = relative_luminance(a);
    float l2 = relative_luminance(b);
    float lighter = std::max(l1, l2);
    float darker = std::min(l1, l2);
    return (lighter + 0.05f) / (darker + 0.05f);
}

std::string rgb_to_hex(const Rgb& rgb) {
    std::ostringstream oss;
    oss << '#' << std::uppercase << std::hex << std::setfill('0')
        << std::setw(2) << clampi(rgb.r, 0, 255)
        << std::setw(2) << clampi(rgb.g, 0, 255)
        << std::setw(2) << clampi(rgb.b, 0, 255);
    return oss.str();
}

bool hex_to_rgb(const std::string& text, Rgb& out) {
    std::string t = text;
    if (!t.empty() && t[0] == '#') t = t.substr(1);
    if (t.size() == 3) {
        t = std::string{t[0], t[0], t[1], t[1], t[2], t[2]};
    }
    if (t.size() != 6) return false;
    auto hex = [](char c) -> int {
        if (c >= '0' && c <= '9') return c - '0';
        if (c >= 'a' && c <= 'f') return c - 'a' + 10;
        if (c >= 'A' && c <= 'F') return c - 'A' + 10;
        return -1;
    };
    int v[6];
    for (int i = 0; i < 6; ++i) {
        v[i] = hex(t[i]);
        if (v[i] < 0) return false;
    }
    out.r = v[0] * 16 + v[1];
    out.g = v[2] * 16 + v[3];
    out.b = v[4] * 16 + v[5];
    return true;
}

void derive_outline_and_glow(const Rgb& hair, Rgb& outline, Rgb& glow) {
    float h, s, v;
    rgb_to_hsv(hair, h, s, v);
    if (s < 0.12f) {
        if (v < 0.35f) {
            outline = Rgb{0x12, 0x12, 0x18};
            glow = Rgb{0x7A, 0x7A, 0x88};
            return;
        }
        if (v > 0.78f) {
            outline = Rgb{0x3A, 0x3F, 0x4A};
            glow = Rgb{0xB8, 0xBC, 0xC8};
            return;
        }
        outline = Rgb{0x1E, 0x2A, 0x44};
        glow = Rgb{0x8F, 0xA4, 0xC8};
        return;
    }
    float outline_s = clampf(std::max(s * 2.55f, 0.52f), 0.52f, 0.78f);
    float outline_v = 0.42f;
    float glow_s = clampf(std::max(s * 2.05f, 0.42f), 0.42f, 0.62f);
    float glow_v = 0.91f;
    outline = hsv_to_rgb(h, outline_s, outline_v);
    glow = hsv_to_rgb(h, glow_s, glow_v);
    if (contrast_ratio(outline, kWhite) < 4.5f) {
        outline_v = 0.32f;
        outline = hsv_to_rgb(h, std::min(0.82f, outline_s + 0.06f), outline_v);
    }
}

Palette fallback_palette(const std::string& kind) {
    Palette p;
    p.source = "fallback";
    if (kind == "black") {
        p.hair = Rgb{0x2C, 0x2C, 0x32};
        p.outline = Rgb{0x12, 0x12, 0x18};
        p.glow = Rgb{0x7A, 0x7A, 0x88};
    } else if (kind == "silver") {
        p.hair = Rgb{0xE4, 0xE6, 0xEE};
        p.outline = Rgb{0x3A, 0x3F, 0x4A};
        p.glow = Rgb{0xB8, 0xBC, 0xC8};
    } else if (kind == "narration") {
        p.hair = Rgb{0xD8, 0xD2, 0xC8};
        p.outline = Rgb{0x2A, 0x27, 0x24};
        p.glow = Rgb{0x8A, 0x84, 0x7C};
    } else {
        p.hair = Rgb{0xC8, 0xD0, 0xDC};
        p.outline = Rgb{0x1E, 0x2A, 0x44};
        p.glow = Rgb{0x8F, 0xA4, 0xC8};
    }
    return p;
}

Palette narration_palette() { return fallback_palette("narration"); }

Palette palette_from_sample(const SampleResult& sample) {
    if (sample.fallback) {
        std::string kind = "default";
        if (sample.reason.find("black") != std::string::npos) kind = "black";
        else if (sample.reason.find("silver") != std::string::npos ||
                 sample.reason.find("white") != std::string::npos) kind = "silver";
        return fallback_palette(kind);
    }
    Palette p;
    p.hair = sample.hair;
    derive_outline_and_glow(sample.hair, p.outline, p.glow);
    p.source = "sampled";
    return p;
}

SampleResult sample_hair_rgb(const std::vector<Rgb>& pixels, int width, int height) {
    SampleResult empty;
    if (width <= 0 || height <= 0 || (int)pixels.size() < width * height) {
        empty.reason = "empty";
        return empty;
    }
    auto bust = sample_region(pixels, width, height, 0.00f, 0.56f, 0.28f, 0.96f, "bust");
    if (!bust.fallback && bust.reason == "ok") return bust;
    if (bust.fallback && (bust.reason == "black_hair" || bust.reason == "silver_hair")) {
        auto head = sample_region(pixels, width, height, 0.32f, 0.06f, 0.70f, 0.44f, "head");
        if (!head.fallback && head.reason == "ok") return head;
        return bust;
    }
    auto head = sample_region(pixels, width, height, 0.32f, 0.06f, 0.70f, 0.44f, "head");
    if (!head.fallback && head.reason == "ok") return head;
    if (head.fallback && (head.reason == "black_hair" || head.reason == "silver_hair" || head.reason == "no_cluster"))
        return head;
    if (bust.fallback && (bust.reason == "black_hair" || bust.reason == "silver_hair" || bust.reason == "no_cluster"))
        return bust;
    empty.reason = "cg_or_empty";
    return empty;
}

SampleResult sample_hair_rgba(const std::vector<Rgba>& pixels, int width, int height) {
    SampleResult r;
    r.region = "layer";
    if (width <= 0 || height <= 0 || (int)pixels.size() < width * height) {
        r.reason = "empty";
        return r;
    }
    std::vector<Rgb> rgb(width * height);
    std::vector<char> opaque(width * height, 0);
    int opaque_n = 0;
    for (int i = 0; i < width * height; ++i) {
        rgb[i] = Rgb{pixels[i].r, pixels[i].g, pixels[i].b};
        if (pixels[i].a >= 24) {
            opaque[i] = 1;
            opaque_n++;
        }
    }
    if (opaque_n < 40) {
        r.reason = "transparent";
        return r;
    }
    RegionStats st = analyze_region(rgb, &opaque);
    r.hair_pixels = st.hair_pixels;
    r.skin_ratio = st.skin_ratio;
    Rgb hair;
    if (cluster_hair(st, hair) && (looks_like_portrait(st) || st.hair_pixels >= 80)) {
        r.hair = hair;
        r.fallback = false;
        r.reason = "ok";
        return r;
    }
    auto reason = achromatic_reason(st);
    if (!reason.empty()) {
        r.hair = Rgb{0, 0, 0};
        r.fallback = true;
        r.reason = reason;
        return r;
    }
    r.reason = "no_cluster";
    return r;
}

bool is_pinkish(const Rgb& rgb) {
    float h, s, v;
    rgb_to_hsv(rgb, h, s, v);
    float hue = h * 360.0f;
    return s >= 0.12f && v >= 0.45f && (hue >= 320.0f || hue <= 20.0f);
}

}  // namespace chromasub
