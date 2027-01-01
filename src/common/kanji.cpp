#include "kanji.hpp"

#include <cctype>
#include <cstdint>
#include <unordered_map>

namespace chromasub {
namespace {

bool decode_utf8(const std::string& s, size_t& i, uint32_t& cp) {
    if (i >= s.size()) return false;
    unsigned char c = static_cast<unsigned char>(s[i]);
    if (c < 0x80) {
        cp = c;
        i += 1;
        return true;
    }
    int need = 0;
    if ((c & 0xE0) == 0xC0) {
        cp = c & 0x1F;
        need = 1;
    } else if ((c & 0xF0) == 0xE0) {
        cp = c & 0x0F;
        need = 2;
    } else if ((c & 0xF8) == 0xF0) {
        cp = c & 0x07;
        need = 3;
    } else {
        cp = c;
        i += 1;
        return true;
    }
    if (i + need >= s.size() + 0 && i + need > s.size() - 1 && i + (size_t)need >= s.size()) {
        // keep going with bounds check below
    }
    if (i + (size_t)need >= s.size()) {
        cp = c;
        i += 1;
        return true;
    }
    for (int k = 1; k <= need; ++k) {
        unsigned char cc = static_cast<unsigned char>(s[i + k]);
        if ((cc & 0xC0) != 0x80) {
            cp = c;
            i += 1;
            return true;
        }
        cp = (cp << 6) | (cc & 0x3F);
    }
    i += 1 + need;
    return true;
}

void append_utf8(std::string& out, uint32_t cp) {
    if (cp < 0x80) {
        out.push_back(static_cast<char>(cp));
    } else if (cp < 0x800) {
        out.push_back(static_cast<char>(0xC0 | (cp >> 6)));
        out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
    } else if (cp < 0x10000) {
        out.push_back(static_cast<char>(0xE0 | (cp >> 12)));
        out.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
        out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
    } else {
        out.push_back(static_cast<char>(0xF0 | (cp >> 18)));
        out.push_back(static_cast<char>(0x80 | ((cp >> 12) & 0x3F)));
        out.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
        out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
    }
}

uint32_t fold_variant(uint32_t cp) {
    switch (cp) {
        case 0x6075: return 0x60E0;  // 恵 -> 惠
        case 0x6AFB: return 0x6A31;  // 櫻 -> 樱
        case 0x685C: return 0x6A31;  // 桜 -> 樱
        case 0x6FA4: return 0x6CFD;  // 澤 -> 泽
        case 0x6CA2: return 0x6CFD;  // 沢 -> 泽
        case 0x9F4B: return 0x658B;  // 齋 -> 斋
        case 0x658E: return 0x658B;  // 斎 -> 斋
        case 0x570B: return 0x56FD;  // 國 -> 国
        case 0x5B78: return 0x5B66;  // 學 -> 学
        case 0x9F8D: return 0x9F99;  // 龍 -> 龙
        case 0x7ADC: return 0x9F99;  // 竜 -> 龙
        case 0x6FF1: return 0x6EE8;  // 濱 -> 滨
        case 0x6D5C: return 0x6EE8;  // 浜 -> 滨
        case 0x908A: return 0x8FB9;  // 邊 -> 边
        case 0x8FBA: return 0x8FB9;  // 辺 -> 边
        case 0x5EE3: return 0x5E7F;  // 廣 -> 广
        case 0x5E83: return 0x5E7F;  // 広 -> 广
        case 0x85DD: return 0x827A;  // 藝 -> 艺
        case 0x82B8: return 0x827A;  // 芸 -> 艺
        case 0x5BE6: return 0x5B9E;  // 實 -> 实
        case 0x5B9F: return 0x5B9E;  // 実 -> 实
        case 0x842C: return 0x4E07;  // 萬 -> 万
        case 0x8207: return 0x4E0E;  // 與 -> 与
        case 0x4E9E: return 0x4E9A;  // 亞 -> 亚
        case 0x4E9C: return 0x4E9A;  // 亜 -> 亚
        case 0x689D: return 0x6761;  // 條 -> 条
        case 0x4F86: return 0x6765;  // 來 -> 来
        case 0x6C23: return 0x6C14;  // 氣 -> 气
        case 0x6C17: return 0x6C14;  // 気 -> 气
        case 0x7D72: return 0x4E1D;  // 絲 -> 丝
        case 0x7CF8: return 0x4E1D;  // 糸 -> 丝
        case 0x7E6A: return 0x7ED8;  // 繪 -> 绘
        case 0x7D75: return 0x7ED8;  // 絵 -> 绘
        case 0x9AD4: return 0x4F53;  // 體 -> 体
        case 0x9AEE: return 0x53D1;  // 髮 -> 发
        case 0x9AEA: return 0x53D1;  // 髪 -> 发
        case 0x9B2A: return 0x6597;  // 鬥 -> 斗
        case 0x9B25: return 0x6597;  // 闘 -> 斗
        case 0x81FA: return 0x53F0;  // 臺 -> 台
        case 0x88E1: return 0x91CC;  // 裡 -> 里
        case 0x88CF: return 0x91CC;  // 裏 -> 里
        case 0x5CF0: return 0x5CF0;  // 峯/峰 keep
        case 0x5CF6: return 0x5C9B;  // 島 -> 岛
        case 0x5D8B: return 0x5C9B;  // 嶋 -> 岛
        case 0x702C: return 0x6FD1;  // 瀬 -> 濑
        case 0x7028: return 0x6FD1;  // 瀨 -> 濑
        case 0x7A42: return 0x7A57;  // 穂 -> 穗
        case 0x771E: return 0x771F;  // 眞 -> 真
        case 0x51DC: return 0x51DB;  // 凜 -> 凛
        default: break;
    }
    return cp;
}

bool is_space_cp(uint32_t cp) {
    return cp == 0x20 || cp == 0x09 || cp == 0x0A || cp == 0x0D || cp == 0x3000 || cp == 0xA0;
}

bool is_strip_cp(uint32_t cp) {
    switch (cp) {
        case '[':
        case ']':
        case 0x3010:  // 【
        case 0x3011:  // 】
        case 0x300C:  // 「
        case 0x300D:  // 」
        case 0x300E:
        case 0x300F:
        case ':':
        case 0xFF1A:
            return true;
        default:
            return false;
    }
}

}  // namespace

std::string normalize_speaker_key(const std::string& name) {
    std::string out;
    out.reserve(name.size());
    size_t i = 0;
    uint32_t cp = 0;
    while (decode_utf8(name, i, cp)) {
        if (is_space_cp(cp) || is_strip_cp(cp)) continue;
        cp = fold_variant(cp);
        if (cp >= 'A' && cp <= 'Z') cp = cp - 'A' + 'a';
        append_utf8(out, cp);
    }
    return out;
}

bool speaker_keys_equal(const std::string& a, const std::string& b) {
    return normalize_speaker_key(a) == normalize_speaker_key(b);
}

bool is_blank_speaker(const std::string& name) {
    return normalize_speaker_key(name).empty();
}

}  // namespace chromasub
