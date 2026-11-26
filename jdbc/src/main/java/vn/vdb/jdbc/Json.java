package vn.vdb.jdbc;

import java.math.BigDecimal;
import java.util.*;

/** JSON codec for the bounded VDB wire frames. */
final class Json {
    private final String source;
    private int pos;
    private Json(String source) { this.source = source; }

    static Object parse(String source) {
        Json parser = new Json(source);
        Object value = parser.value(0);
        parser.space();
        if (parser.pos != source.length()) throw parser.invalid();
        return value;
    }
    private IllegalArgumentException invalid() {
        return new IllegalArgumentException("Invalid JSON at offset " + pos);
    }
    private void space() {
        while (pos < source.length() && " \r\n\t".indexOf(source.charAt(pos)) >= 0) pos++;
    }
    private boolean take(char c) {
        space();
        if (pos < source.length() && source.charAt(pos) == c) { pos++; return true; }
        return false;
    }
    private void expect(char c) { if (!take(c)) throw invalid(); }
    private Object value(int depth) {
        if (depth > 64) throw invalid();
        space();
        if (pos >= source.length()) throw invalid();
        char c = source.charAt(pos);
        if (c == '"') return string();
        if (take('{')) {
            Map<String,Object> map = new LinkedHashMap<>();
            if (!take('}')) {
                do { String key = string(); expect(':'); map.put(key, value(depth + 1)); }
                while (take(','));
                expect('}');
            }
            return map;
        }
        if (take('[')) {
            List<Object> list = new ArrayList<>();
            if (!take(']')) {
                do { list.add(value(depth + 1)); } while (take(','));
                expect(']');
            }
            return list;
        }
        for (String word : List.of("true", "false", "null")) {
            if (source.startsWith(word, pos)) {
                pos += word.length();
                return word.equals("null") ? null : Boolean.valueOf(word);
            }
        }
        int start = pos;
        while (pos < source.length() && "-+0123456789.eE".indexOf(source.charAt(pos)) >= 0) pos++;
        String number = source.substring(start, pos);
        if (!number.matches("-?(0|[1-9][0-9]*)(\\.[0-9]+)?([eE][+-]?[0-9]+)?")) throw invalid();
        try {
            if (!number.contains(".") && !number.contains("e") && !number.contains("E")) return Long.valueOf(number);
        } catch (NumberFormatException ignored) {}
        return new BigDecimal(number);
    }
    private String string() {
        expect('"');
        StringBuilder out = new StringBuilder();
        while (pos < source.length()) {
            char c = source.charAt(pos++);
            if (c == '"') return out.toString();
            if (c < 32) throw invalid();
            if (c != '\\') { out.append(c); continue; }
            if (pos >= source.length()) throw invalid();
            switch (source.charAt(pos++)) {
                case '"': out.append('"'); break;
                case '\\': out.append('\\'); break;
                case '/': out.append('/'); break;
                case 'b': out.append('\b'); break;
                case 'f': out.append('\f'); break;
                case 'n': out.append('\n'); break;
                case 'r': out.append('\r'); break;
                case 't': out.append('\t'); break;
                case 'u':
                    if (pos + 4 > source.length()) throw invalid();
                    out.append((char) Integer.parseInt(source.substring(pos, pos + 4), 16));
                    pos += 4;
                    break;
                default: throw invalid();
            }
        }
        throw invalid();
    }
    static String encode(Object value) {
        if (value == null) return "null";
        if (value instanceof Boolean) return value.toString();
        if (value instanceof Number) return new BigDecimal(value.toString()).toPlainString();
        if (value instanceof String) {
            StringBuilder out = new StringBuilder("\"");
            for (char c : ((String)value).toCharArray()) {
                switch (c) {
                    case '"': out.append("\\\""); break;
                    case '\\': out.append("\\\\"); break;
                    default:
                        if (c < 32) out.append(String.format("\\u%04x", (int)c));
                        else out.append(c);
                }
            }
            return out.append('"').toString();
        }
        StringJoiner joiner;
        if (value instanceof Map) {
            joiner = new StringJoiner(",", "{", "}");
            ((Map<?,?>)value).forEach((k,v) -> joiner.add(encode(k) + ":" + encode(v)));
        } else if (value instanceof Collection) {
            joiner = new StringJoiner(",", "[", "]");
            for (Object item : (Collection<?>)value) joiner.add(encode(item));
        } else throw new IllegalArgumentException("Unsupported JSON value");
        return joiner.toString();
    }
}
