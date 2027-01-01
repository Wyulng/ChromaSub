#include "json.hpp"

#include <cctype>
#include <cstdlib>

namespace chromasub {

const JsonValue* JsonValue::get(const std::string& key) const {
    if (type != JsonType::Object) return nullptr;
    auto it = object.find(key);
    if (it == object.end()) return nullptr;
    return &it->second;
}

std::string json_escape(const std::string& s) {
    std::string out;
    out.push_back('"');
    for (unsigned char c : s) {
        switch (c) {
            case '"': out += "\\\""; break;
            case '\\': out += "\\\\"; break;
            case '\n': out += "\\n"; break;
            case '\r': out += "\\r"; break;
            case '\t': out += "\\t"; break;
            default:
                if (c < 0x20) {
                    const char* hex = "0123456789abcdef";
                    out += "\\u00";
                    out.push_back(hex[c >> 4]);
                    out.push_back(hex[c & 0xf]);
                } else {
                    out.push_back(static_cast<char>(c));
                }
        }
    }
    out.push_back('"');
    return out;
}

namespace {

struct Parser {
    const std::string& s;
    size_t i = 0;
    std::string error;

    explicit Parser(const std::string& text) : s(text) {}

    void skip() {
        while (i < s.size() && (s[i] == ' ' || s[i] == '\t' || s[i] == '\n' || s[i] == '\r')) ++i;
    }

    bool fail(const char* msg) {
        error = msg;
        return false;
    }

    bool parse_value(JsonValue& out) {
        skip();
        if (i >= s.size()) return fail("unexpected end");
        char c = s[i];
        if (c == '{') return parse_object(out);
        if (c == '[') return parse_array(out);
        if (c == '"') return parse_string(out);
        if (c == 't' || c == 'f') return parse_bool(out);
        if (c == 'n') return parse_null(out);
        if (c == '-' || (c >= '0' && c <= '9')) return parse_number(out);
        return fail("unexpected token");
    }

    bool parse_null(JsonValue& out) {
        if (s.compare(i, 4, "null") != 0) return fail("invalid null");
        i += 4;
        out = JsonValue{};
        return true;
    }

    bool parse_bool(JsonValue& out) {
        out = JsonValue{};
        out.type = JsonType::Bool;
        if (s.compare(i, 4, "true") == 0) {
            i += 4;
            out.boolean = true;
            return true;
        }
        if (s.compare(i, 5, "false") == 0) {
            i += 5;
            out.boolean = false;
            return true;
        }
        return fail("invalid bool");
    }

    bool parse_number(JsonValue& out) {
        size_t start = i;
        if (s[i] == '-') ++i;
        if (i >= s.size() || !std::isdigit(static_cast<unsigned char>(s[i]))) return fail("invalid number");
        if (s[i] == '0') {
            ++i;
        } else {
            while (i < s.size() && std::isdigit(static_cast<unsigned char>(s[i]))) ++i;
        }
        if (i < s.size() && s[i] == '.') {
            ++i;
            if (i >= s.size() || !std::isdigit(static_cast<unsigned char>(s[i]))) return fail("invalid fraction");
            while (i < s.size() && std::isdigit(static_cast<unsigned char>(s[i]))) ++i;
        }
        if (i < s.size() && (s[i] == 'e' || s[i] == 'E')) {
            ++i;
            if (i < s.size() && (s[i] == '+' || s[i] == '-')) ++i;
            if (i >= s.size() || !std::isdigit(static_cast<unsigned char>(s[i]))) return fail("invalid exponent");
            while (i < s.size() && std::isdigit(static_cast<unsigned char>(s[i]))) ++i;
        }
        out = JsonValue{};
        out.type = JsonType::Number;
        out.number = std::strtod(s.c_str() + start, nullptr);
        return true;
    }

    bool parse_string(JsonValue& out) {
        if (s[i] != '"') return fail("expected string");
        ++i;
        std::string val;
        while (i < s.size()) {
            unsigned char c = static_cast<unsigned char>(s[i++]);
            if (c == '"') {
                out = JsonValue{};
                out.type = JsonType::String;
                out.str = std::move(val);
                return true;
            }
            if (c == '\\') {
                if (i >= s.size()) return fail("bad escape");
                char e = s[i++];
                switch (e) {
                    case '"': val.push_back('"'); break;
                    case '\\': val.push_back('\\'); break;
                    case '/': val.push_back('/'); break;
                    case 'b': val.push_back('\b'); break;
                    case 'f': val.push_back('\f'); break;
                    case 'n': val.push_back('\n'); break;
                    case 'r': val.push_back('\r'); break;
                    case 't': val.push_back('\t'); break;
                    case 'u': {
                        if (i + 4 > s.size()) return fail("bad unicode escape");
                        unsigned cp = 0;
                        for (int k = 0; k < 4; ++k) {
                            char h = s[i++];
                            cp <<= 4;
                            if (h >= '0' && h <= '9') cp |= h - '0';
                            else if (h >= 'a' && h <= 'f') cp |= h - 'a' + 10;
                            else if (h >= 'A' && h <= 'F') cp |= h - 'A' + 10;
                            else return fail("bad unicode hex");
                        }
                        if (cp < 0x80) val.push_back(static_cast<char>(cp));
                        else if (cp < 0x800) {
                            val.push_back(static_cast<char>(0xC0 | (cp >> 6)));
                            val.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
                        } else {
                            val.push_back(static_cast<char>(0xE0 | (cp >> 12)));
                            val.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
                            val.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
                        }
                        break;
                    }
                    default: return fail("unknown escape");
                }
            } else {
                val.push_back(static_cast<char>(c));
            }
        }
        return fail("unterminated string");
    }

    bool parse_array(JsonValue& out) {
        ++i;
        out = JsonValue{};
        out.type = JsonType::Array;
        skip();
        if (i < s.size() && s[i] == ']') {
            ++i;
            return true;
        }
        while (true) {
            JsonValue v;
            if (!parse_value(v)) return false;
            out.array.push_back(std::move(v));
            skip();
            if (i < s.size() && s[i] == ',') {
                ++i;
                continue;
            }
            if (i < s.size() && s[i] == ']') {
                ++i;
                return true;
            }
            return fail("expected comma or ]");
        }
    }

    bool parse_object(JsonValue& out) {
        ++i;
        out = JsonValue{};
        out.type = JsonType::Object;
        skip();
        if (i < s.size() && s[i] == '}') {
            ++i;
            return true;
        }
        while (true) {
            skip();
            JsonValue key;
            if (!parse_string(key)) return false;
            skip();
            if (i >= s.size() || s[i] != ':') return fail("expected colon");
            ++i;
            JsonValue v;
            if (!parse_value(v)) return false;
            out.object[key.str] = std::move(v);
            skip();
            if (i < s.size() && s[i] == ',') {
                ++i;
                continue;
            }
            if (i < s.size() && s[i] == '}') {
                ++i;
                return true;
            }
            return fail("expected comma or }");
        }
    }
};

}  // namespace

bool parse_json(const std::string& text, JsonValue& out, std::string& error) {
    Parser p(text);
    if (!p.parse_value(out)) {
        error = p.error;
        return false;
    }
    p.skip();
    if (p.i != text.size()) {
        error = "trailing data";
        return false;
    }
    return true;
}

}  // namespace chromasub
