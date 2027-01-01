#pragma once

#include <string>

namespace chromasub {

// UTF-8 speaker-key normalization. 恵凪 and 惠凪 collapse to the same key.
std::string normalize_speaker_key(const std::string& name);
bool speaker_keys_equal(const std::string& a, const std::string& b);
bool is_blank_speaker(const std::string& name);

}  // namespace chromasub
