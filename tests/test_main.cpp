#include "../src/common/color.hpp"
#include "../src/common/config.hpp"
#include "../src/common/diag.hpp"
#include "../src/common/json.hpp"
#include "../src/common/kanji.hpp"
#include "../src/common/lifecycle.hpp"
#include "../src/common/protocol.hpp"

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <string>
#include <vector>

static int g_fails = 0;
static int g_runs = 0;

#define CHECK(cond)                                                                          \
    do {                                                                                     \
        ++g_runs;                                                                            \
        if (!(cond)) {                                                                       \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);              \
            ++g_fails;                                                                       \
        }                                                                                    \
    } while (0)

#define CHECK_EQ(a, b)                                                                       \
    do {                                                                                     \
        ++g_runs;                                                                            \
        if (!((a) == (b))) {                                                                 \
            std::fprintf(stderr, "FAIL %s:%d: %s == %s\n", __FILE__, __LINE__, #a, #b);       \
            ++g_fails;                                                                       \
        }                                                                                    \
    } while (0)

using namespace chromasub;

static void fill_rect(std::vector<Rgb>& px, int w, int h, int x0, int y0, int x1, int y1, Rgb c) {
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 > w) x1 = w;
    if (y1 > h) y1 = h;
    for (int y = y0; y < y1; ++y)
        for (int x = x0; x < x1; ++x) px[y * w + x] = c;
}

static void fill_ellipse(std::vector<Rgb>& px, int w, int h, int cx, int cy, int rx, int ry, Rgb c) {
    for (int y = cy - ry; y <= cy + ry; ++y) {
        for (int x = cx - rx; x <= cx + rx; ++x) {
            if (x < 0 || y < 0 || x >= w || y >= h) continue;
            float nx = float(x - cx) / float(rx);
            float ny = float(y - cy) / float(ry);
            if (nx * nx + ny * ny <= 1.0f) px[y * w + x] = c;
        }
    }
}

static std::vector<Rgb> make_pink_frame(int w, int h) {
    std::vector<Rgb> px(w * h, Rgb{214, 206, 190});
    fill_rect(px, w, h, int(w * 0.22), 110, int(w * 0.92), int(h * 0.58), Rgb{46, 58, 52});
    fill_rect(px, w, h, 0, int(h * 0.70), w, h, Rgb{28, 42, 78});
    // bottom-left bust
    fill_ellipse(px, w, h, 140, int(h * 0.78), 90, 110, Rgb{227, 174, 176});
    fill_ellipse(px, w, h, 140, int(h * 0.80), 48, 58, Rgb{244, 214, 198});
    // upper-center portrait
    fill_ellipse(px, w, h, w / 2, int(h * 0.34), 150, 170, Rgb{227, 174, 176});
    fill_ellipse(px, w, h, w / 2, int(h * 0.36), 80, 95, Rgb{244, 214, 198});
    return px;
}

static std::vector<Rgb> make_black_frame(int w, int h) {
    std::vector<Rgb> px(w * h, Rgb{210, 204, 190});
    fill_rect(px, w, h, 280, 90, 1180, 420, Rgb{48, 58, 52});
    fill_ellipse(px, w, h, 145, 560, 105, 130, Rgb{28, 28, 32});
    fill_ellipse(px, w, h, 145, 553, 57, 65, Rgb{236, 206, 190});
    fill_ellipse(px, w, h, 650, 215, 150, 145, Rgb{24, 24, 28});
    fill_ellipse(px, w, h, 650, 225, 90, 95, Rgb{236, 206, 190});
    return px;
}

static std::vector<Rgb> make_silver_frame(int w, int h) {
    std::vector<Rgb> px(w * h, Rgb{210, 204, 190});
    fill_rect(px, w, h, 280, 90, 1180, 420, Rgb{48, 58, 52});
    fill_ellipse(px, w, h, 145, 560, 105, 130, Rgb{228, 230, 236});
    fill_ellipse(px, w, h, 145, 553, 57, 65, Rgb{236, 206, 190});
    fill_ellipse(px, w, h, 650, 215, 150, 145, Rgb{232, 234, 240});
    fill_ellipse(px, w, h, 650, 225, 90, 95, Rgb{236, 206, 190});
    return px;
}

static std::vector<Rgb> make_cg_frame(int w, int h) {
    std::vector<Rgb> px(w * h, Rgb{86, 112, 148});
    fill_rect(px, w, h, 0, 420, w, h, Rgb{46, 78, 64});
    fill_ellipse(px, w, h, 970, 150, 70, 70, Rgb{240, 220, 120});
    return px;
}

static void test_outline_glow() {
    Rgb outline, glow;
    Rgb hair;
    CHECK(hex_to_rgb("#E3AEB0", hair));
    derive_outline_and_glow(hair, outline, glow);
    Rgb target_o, target_g;
    hex_to_rgb("#6B292D", target_o);
    hex_to_rgb("#EB7C81", target_g);
    CHECK(std::abs(outline.r - target_o.r) <= 16);
    CHECK(std::abs(outline.g - target_o.g) <= 16);
    CHECK(std::abs(outline.b - target_o.b) <= 16);
    CHECK(std::abs(glow.r - target_g.r) <= 16);
    CHECK(std::abs(glow.g - target_g.g) <= 16);
    CHECK(std::abs(glow.b - target_g.b) <= 16);
    CHECK(relative_luminance(outline) < 0.20f);
    CHECK(contrast_ratio(outline, Rgb{255, 255, 255}) >= 4.5f);
    float h, s, v;
    rgb_to_hsv(outline, h, s, v);
    CHECK(s >= 0.45f);
    CHECK(v <= 0.50f);
    float hs, ss, vs, hg, sg, vg;
    rgb_to_hsv(hair, hs, ss, vs);
    rgb_to_hsv(glow, hg, sg, vg);
    CHECK(sg > ss);
    CHECK(sg <= 0.70f);
    CHECK(vg >= 0.80f);

    auto narration = narration_palette();
    CHECK(rgb_to_hex(narration.outline) == "#000000");
    CHECK(rgb_to_hex(narration.glow) == "#000000");
    auto black = fallback_palette("black");
    auto silver = fallback_palette("silver");
    CHECK(contrast_ratio(black.outline, Rgb{255, 255, 255}) >= 4.5f);
    CHECK(contrast_ratio(silver.outline, Rgb{255, 255, 255}) >= 4.5f);
}

static void test_sampler() {
    auto pink = make_pink_frame(1280, 720);
    auto r = sample_hair_rgb(pink, 1280, 720);
    CHECK(!r.fallback);
    CHECK(r.region == "bust" || r.region == "head");
    CHECK(is_pinkish(r.hair));
    CHECK(r.hair.r > r.hair.g && r.hair.r > r.hair.b);
    CHECK(r.region == "bust");

    auto black = sample_hair_rgb(make_black_frame(1280, 720), 1280, 720);
    CHECK(black.fallback);
    CHECK(black.reason.find("black") != std::string::npos);

    auto silver = sample_hair_rgb(make_silver_frame(1280, 720), 1280, 720);
    CHECK(silver.fallback);
    CHECK(silver.reason.find("silver") != std::string::npos || silver.reason.find("white") != std::string::npos);

    auto cg = sample_hair_rgb(make_cg_frame(1280, 720), 1280, 720);
    CHECK(cg.fallback);

    // Layer sampler with alpha: transparent background, pink hair, skin face.
    const int lw = 180, lh = 220;
    std::vector<Rgba> layer(lw * lh, Rgba{0, 0, 0, 0});
    for (int y = 0; y < lh; ++y) {
        for (int x = 0; x < lw; ++x) {
            float nx = (x - 90) / 70.0f;
            float ny = (y - 90) / 80.0f;
            if (nx * nx + ny * ny <= 1.0f) layer[y * lw + x] = Rgba{227, 174, 176, 255};
            float fx = (x - 90) / 38.0f;
            float fy = (y - 110) / 46.0f;
            if (fx * fx + fy * fy <= 1.0f) layer[y * lw + x] = Rgba{244, 214, 198, 255};
        }
    }
    auto sampled = sample_hair_rgba(layer, lw, lh);
    CHECK(!sampled.fallback);
    CHECK(is_pinkish(sampled.hair));
}

static void test_kanji() {
    CHECK(normalize_speaker_key("恵凪") == normalize_speaker_key("惠凪"));
    CHECK(normalize_speaker_key("恵凪") == "惠凪");
    CHECK(speaker_keys_equal("【 恵凪 】", "惠凪"));
    CHECK(is_blank_speaker(""));
    CHECK(is_blank_speaker("   "));
    CHECK(is_blank_speaker("　"));
    CHECK(!is_blank_speaker("杏珠"));
    CHECK(normalize_speaker_key("櫻") == normalize_speaker_key("樱"));
}

static void test_json_and_config() {
    JsonValue v;
    std::string err;
    CHECK(parse_json("{\"enabled\":true,\"n\":1.5,\"s\":\"惠凪\",\"a\":[1,2]}", v, err));
    CHECK(v.type == JsonType::Object);
    CHECK(v.get("enabled") && v.get("enabled")->boolean);
    CHECK(v.get("s") && v.get("s")->str == "惠凪");

    Config cfg;
    CHECK(parse_config_json(
        "{"
        "\"enabled\": false,"
        "\"outlineStrength\": 1.4,"
        "\"glowStrength\": 0.2,"
        "\"fontSize\": 22,"
        "\"mainLangFontScale\": 1.1,"
        "\"subLangFontScale\": 1.25,"
        "\"speakerFontScale\": 1.2,"
        "\"colorOverrides\": {\"恵凪\": \"#E3AEB0\", \"杏珠\": \"#88AACC\"}"
        "}",
        cfg, err));
    CHECK(!cfg.enabled);
    CHECK(std::fabs(cfg.outline_strength - 1.4f) < 0.001f);
    CHECK(cfg.font_size == 22);
    CHECK(cfg.color_overrides.count("惠凪") == 1);
    CHECK(cfg.color_overrides["惠凪"] == "#E3AEB0");
    CHECK(cfg.color_overrides.count("杏珠") == 1);

    std::string dumped = config_to_json(cfg);
    Config again;
    CHECK(parse_config_json(dumped, again, err));
    CHECK(again.color_overrides["惠凪"] == "#E3AEB0");

    std::string tjs = config_to_tjs_literal(cfg);
    CHECK(tjs.find("enabled:false") != std::string::npos);
    CHECK(tjs.find("惠凪") != std::string::npos);

    const char* path = "/tmp/chromasub_test_config.json";
    CHECK(save_config_file(path, cfg, err));
    Config loaded;
    CHECK(load_config_file(path, loaded, err));
    CHECK(loaded.font_size == 22);

    Config bad;
    CHECK(!parse_config_json("{", bad, err));
}

static void test_protocol() {
    CHECK(WM_CHROMASUB_INIT == 0x8000 + 0x353);
    CHECK(WM_CHROMASUB_RELOAD != WM_CHROMASUB_INIT);
    CHECK(WM_CHROMASUB_UNLOAD != WM_CHROMASUB_RELOAD);
    CHECK(WM_CHROMASUB_PING != WM_CHROMASUB_UNLOAD);
    CHECK(CHROMASUB_PING_MAGIC == 0x43534231u);
}

static void test_hex_roundtrip() {
    Rgb c;
    CHECK(hex_to_rgb("E3AEB0", c));
    CHECK(c.r == 0xE3 && c.g == 0xAE && c.b == 0xB0);
    CHECK(rgb_to_hex(c) == "#E3AEB0");
    CHECK(!hex_to_rgb("xyz", c));
}

static void test_piledcopy_capture_and_logs() {
    CHECK(layer_needs_capture(1, 1));
    CHECK(layer_needs_capture(1, 220));
    CHECK(!layer_needs_capture(180, 220));
    CHECK(win_path_to_storage("C:\\Users\\x\\AppData\\Roaming\\ChromaSub\\plugin.log") ==
          "file://./c/Users/x/AppData/Roaming/ChromaSub/plugin.log");

    // EnvGraphicLayer stand-in: parent bitmap is 1x1, artwork lives on a child.
    const int cw = 180, ch = 220;
    std::vector<Rgba> child(cw * ch, Rgba{0, 0, 0, 0});
    for (int y = 0; y < ch; ++y) {
        for (int x = 0; x < cw; ++x) {
            float nx = (x - 90) / 70.0f;
            float ny = (y - 90) / 80.0f;
            if (nx * nx + ny * ny <= 1.0f) child[y * cw + x] = Rgba{227, 174, 176, 255};
            float fx = (x - 90) / 38.0f;
            float fy = (y - 110) / 46.0f;
            if (fx * fx + fy * fy <= 1.0f) child[y * cw + x] = Rgba{244, 214, 198, 255};
        }
    }
    std::vector<Rgba> captured(cw * ch, Rgba{0, 0, 0, 0});
    composite_child_rgba(captured, cw, ch, child, cw, ch, 0, 0);
    auto sampled = sample_hair_rgba(captured, cw, ch);
    CHECK(!sampled.fallback);
    CHECK(is_pinkish(sampled.hair));

    // Direct 1x1 read cannot produce a portrait sample.
    std::vector<Rgba> one(1, Rgba{227, 174, 176, 255});
    auto tiny = sample_hair_rgba(one, 1, 1);
    CHECK(tiny.fallback);

    std::string dn = format_drawname_log("大梦", "大梦", false);
    CHECK(dn.find("drawName speaker=\"大梦\"") != std::string::npos);
    CHECK(dn.find("narration=false") != std::string::npos);
    std::string pal = format_palette_log("大梦", "#20FF20", "#0B5A0B", "#7CFF7C", "override");
    CHECK(pal.find("hair=#20FF20") != std::string::npos);
    CHECK(pal.find("outline=#0B5A0B") != std::string::npos);
    CHECK(pal.find("glow=#7CFF7C") != std::string::npos);
    CHECK(pal.find("reason=override") != std::string::npos);
}

static void test_reload_detach_idempotency() {
    PluginLifecycle life;
    CHECK(life.begin_start());
    CHECK(life.begin_start());  // second attach is idempotent
    CHECK(life.note_subclass());
    CHECK(life.note_subclass());  // never subclass twice
    CHECK_EQ(life.subclass_count, 1);
    CHECK(life.mark_ready());
    CHECK(life.note_hooks_installed());
    CHECK(life.note_hooks_installed());  // never install TJS hooks twice
    CHECK_EQ(life.hook_install_count, 1);

    for (int i = 0; i < 5; ++i) {
        CHECK(life.can_reload());
        CHECK(life.begin_reload());
        CHECK(!life.begin_reload());  // refuse re-entrant reload
        CHECK(!life.begin_unload());  // refuse detach while TJS is executing
        CHECK(life.end_reload());
    }
    CHECK_EQ(life.reload_count, 5);
    CHECK(life.is_ready());

    CHECK(life.begin_unload());
    CHECK(life.begin_unload());  // repeated --detach
    CHECK(life.end_unload());
    CHECK(life.end_unload());
    CHECK_EQ(life.unload_count, 1);
    CHECK(!life.can_reload());
    CHECK(life.begin_unload());  // detach when already stopped
    CHECK(life.end_unload());

    PluginLifecycle idle;
    CHECK(idle.begin_unload());
    CHECK(idle.end_unload());
    CHECK(!idle.begin_reload());
}

int main() {
    test_outline_glow();
    test_sampler();
    test_kanji();
    test_json_and_config();
    test_protocol();
    test_hex_roundtrip();
    test_piledcopy_capture_and_logs();
    test_reload_detach_idempotency();
    if (g_fails) {
        std::fprintf(stderr, "%d / %d checks failed\n", g_fails, g_runs);
        return 1;
    }
    std::printf("All %d checks passed\n", g_runs);
    return 0;
}
