#pragma once

#include <map>
#include <string>
#include <vector>

namespace chromasub {

enum class JsonType { Null, Bool, Number, String, Array, Object };

struct JsonValue {
    JsonType type = JsonType::Null;
    bool boolean = false;
    double number = 0.0;
    std::string str;
    std::vector<JsonValue> array;
    std::map<std::string, JsonValue> object;

    bool is_null() const { return type == JsonType::Null; }
    const JsonValue* get(const std::string& key) const;
};

bool parse_json(const std::string& text, JsonValue& out, std::string& error);
std::string json_escape(const std::string& s);

}  // namespace chromasub
