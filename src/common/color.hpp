#pragma once

#include <cstdint>
#include <string>
#include <vector>

namespace chromasub {

struct Rgb {
    int r = 0;
    int g = 0;
    int b = 0;
};

struct Rgba {
    int r = 0;
    int g = 0;
    int b = 0;
    int a = 255;
};

struct SampleResult {
    Rgb hair{200, 208, 220};
    std::string region = "none";
    bool fallback = true;
    std::string reason = "empty";
    int hair_pixels = 0;
    float skin_ratio = 0.0f;
};

struct Palette {
    Rgb hair{200, 208, 220};
    Rgb outline{0x1E, 0x2A, 0x44};
    Rgb glow{0x8F, 0xA4, 0xC8};
    std::string source = "fallback";
};

float clamp01(float v);
Rgb hsv_to_rgb(float h, float s, float v);
void rgb_to_hsv(const Rgb& rgb, float& h, float& s, float& v);
float relative_luminance(const Rgb& rgb);
float contrast_ratio(const Rgb& a, const Rgb& b);

std::string rgb_to_hex(const Rgb& rgb);
bool hex_to_rgb(const std::string& text, Rgb& out);

// Style A: dark-saturated outline + restrained glow. #E3AEB0 -> ~#6B292D / ~#EB7C81
void derive_outline_and_glow(const Rgb& hair, Rgb& outline, Rgb& glow);
Palette palette_from_sample(const SampleResult& sample);
Palette fallback_palette(const std::string& kind);
Palette narration_palette();

// Screenshot-style sampler (bust then head), used by unit tests with synthetic frames.
SampleResult sample_hair_rgb(const std::vector<Rgb>& pixels, int width, int height);

// In-engine layer sampler: honor alpha, ignore transparent background.
SampleResult sample_hair_rgba(const std::vector<Rgba>& pixels, int width, int height);

bool is_pinkish(const Rgb& rgb);

}  // namespace chromasub
