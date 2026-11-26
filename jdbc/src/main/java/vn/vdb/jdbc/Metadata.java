package vn.vdb.jdbc;

import java.lang.reflect.Method;
import java.sql.*;
import java.util.*;
import java.util.regex.Pattern;

/** Catalog and table metadata from VDB's SHOW and DESCRIBE commands. */
final class Metadata extends Jdbc.Handler {
    private final Jdbc.Session session;
    Metadata(Jdbc.Session session) { this.session = session; }

    @SuppressWarnings("unchecked")
    private List<List<Object>> query(String sql) throws SQLException {
        List<Map<String,Object>> result = session.query(sql, null);
        if (result.size() != 1 || !(result.get(0).get("rows") instanceof List))
            throw new SQLException("Invalid metadata response", "HY000");
        return (List<List<Object>>)result.get(0).get("rows");
    }
    private List<String> names(String sql) throws SQLException {
        List<String> names = new ArrayList<>();
        for (List<Object> row : query(sql)) names.add((String)row.get(0));
        return names;
    }
    private static boolean matches(String text, String pattern) {
        if (pattern == null) return true;
        StringBuilder regex = new StringBuilder();
        for (int i = 0; i < pattern.length(); i++) {
            char c = pattern.charAt(i);
            if (c == '\\' && i + 1 < pattern.length()) regex.append(Pattern.quote(String.valueOf(pattern.charAt(++i))));
            else if (c == '%') regex.append(".*");
            else if (c == '_') regex.append('.');
            else regex.append(Pattern.quote(String.valueOf(c)));
        }
        return Pattern.compile(regex.toString(), Pattern.CASE_INSENSITIVE | Pattern.DOTALL).matcher(text).matches();
    }
    private List<String> catalogs(String catalog) throws SQLException {
        if (catalog == null) return names("SHOW DATABASES;");
        if (catalog.isEmpty()) return List.of();
        List<String> matching = new ArrayList<>();
        for (String name : names("SHOW DATABASES;")) if (name.equalsIgnoreCase(catalog)) matching.add(name);
        return matching;
    }
    private static List<Object> row(Object... cells) { return Arrays.asList(cells); }
    private static ResultSet result(String columns, List<List<Object>> rows, int... types) {
        List<String> labels = Arrays.asList(columns.split(" "));
        return Jdbc.Rows.make(labels, rows, types);
    }
    private static int sqlType(String name) {
        switch (name.toUpperCase(Locale.ROOT)) {
            case "INT": case "INTEGER": return Types.INTEGER;
            case "REAL": return Types.REAL;
            case "BOOLEAN": return Types.BOOLEAN;
            case "TEXT": return Types.LONGVARCHAR;
            case "VARCHAR": return Types.VARCHAR;
            default: return Types.OTHER;
        }
    }
    private List<List<Object>> describe(String table) throws SQLException {
        if (!table.matches("[A-Za-z_][A-Za-z0-9_]*")) throw new SQLException("Invalid table name", "42000");
        return query("DESCRIBE " + table + ";");
    }
    private List<List<Object>> tables(String catalog, String schema, String table, String[] types) throws SQLException {
        List<List<Object>> rows = new ArrayList<>();
        if (!matches("", schema) || (types != null && !Arrays.asList(types).contains("TABLE"))) return rows;
        String previous = session.catalog;
        try {
            for (String db : catalogs(catalog)) {
                if (!db.equals(session.catalog)) session.select(db);
                for (String name : names("SHOW TABLES;")) {
                    if (matches(name, table)) rows.add(row(db, null, name, "TABLE", null, null, null, null, null, null));
                }
            }
        } finally { if (!previous.equals(session.catalog) && !session.wire.closed()) session.select(previous); }
        return rows;
    }
    private List<List<Object>> columns(String catalog, String schema, String table, String column) throws SQLException {
        List<List<Object>> rows = new ArrayList<>();
        String previous = session.catalog;
        try {
            for (List<Object> t : tables(catalog, schema, table, null)) {
                String db = (String)t.get(0), name = (String)t.get(2);
                if (!db.equals(session.catalog)) session.select(db);
                int ordinal = 0;
                for (List<Object> c : describe(name)) {
                    ordinal++;
                    String label = (String)c.get(0), type = (String)c.get(1);
                    if (!matches(label, column)) continue;
                    int code = sqlType(type);
                    int size = ((Number)c.get(2)).intValue();
                    if (code == Types.INTEGER) size = 10;
                    if (code == Types.REAL) size = 15;
                    if (code == Types.BOOLEAN) size = 1;
                    boolean notNull = Jdbc.Rows.flag(c.get(3));
                    rows.add(row(db, null, name, label, code, type, size == 0 ? null : size, null, null,
                        code == Types.INTEGER || code == Types.REAL ? 10 : null,
                        notNull ? DatabaseMetaData.columnNoNulls : DatabaseMetaData.columnNullable,
                        null, null, null, null, code == Types.VARCHAR && size > 0 ? size : null, ordinal,
                        notNull ? "NO" : "YES", null, null, null, null, "NO", "NO"));
                }
            }
        } finally { if (!previous.equals(session.catalog) && !session.wire.closed()) session.select(previous); }
        return rows;
    }
    private List<List<Object>> keys(String catalog, String schema, String table) throws SQLException {
        List<List<Object>> rows = new ArrayList<>();
        String previous = session.catalog;
        try {
            for (List<Object> t : tables(catalog, schema, null, null)) {
                if (table == null || !table.equalsIgnoreCase((String)t.get(2))) continue;
                String db = (String)t.get(0);
                if (!db.equals(session.catalog)) session.select(db);
                short position = 0;
                for (List<Object> c : describe((String)t.get(2))) {
                    if (Jdbc.Rows.flag(c.get(5))) rows.add(row(db, null, t.get(2), c.get(0), ++position, null));
                }
            }
        } finally { if (!previous.equals(session.catalog) && !session.wire.closed()) session.select(previous); }
        return rows;
    }

    @Override Object call(Object self, Method method, Object[] a) throws SQLException {
        synchronized (session) {
            session.check();
            return metadata(method, a);
        }
    }
    private Object metadata(Method method, Object[] a) throws SQLException {
        final int S = Types.VARCHAR, I = Types.INTEGER, H = Types.SMALLINT, B = Types.BOOLEAN;
        String name = method.getName();
        switch (name) {
            case "getConnection": return session.connection;
            case "getURL": return session.url;
            case "getUserName": return session.user;
            case "getDatabaseProductName": return "VDB";
            case "getDatabaseProductVersion": case "getDriverVersion": return VDBCDriver.VERSION;
            case "getDriverName": return "VDBC JDBC";
            case "getDriverMajorVersion": case "getDatabaseMajorVersion": return 0;
            case "getDriverMinorVersion": case "getDatabaseMinorVersion": return 1;
            case "getJDBCMajorVersion": return 4;
            case "getJDBCMinorVersion": return 2;
            case "getSQLStateType": return DatabaseMetaData.sqlStateSQL;
            case "getCatalogTerm": return "database";
            case "getSchemaTerm": return "schema";
            case "getProcedureTerm": return "procedure";
            case "getCatalogSeparator": return ".";
            case "getIdentifierQuoteString": return " ";
            case "getSearchStringEscape": return "\\";
            case "getExtraNameCharacters": case "getSQLKeywords": case "getNumericFunctions":
            case "getStringFunctions": case "getSystemFunctions": case "getTimeDateFunctions": return "";
            case "getDefaultTransactionIsolation": return Connection.TRANSACTION_REPEATABLE_READ;
            case "getResultSetHoldability": return ResultSet.CLOSE_CURSORS_AT_COMMIT;
            case "supportsTransactionIsolationLevel": return (int)a[0] == Connection.TRANSACTION_REPEATABLE_READ;
            case "supportsResultSetType": return (int)a[0] == ResultSet.TYPE_FORWARD_ONLY;
            case "supportsResultSetConcurrency": return (int)a[0] == ResultSet.TYPE_FORWARD_ONLY && (int)a[1] == ResultSet.CONCUR_READ_ONLY;
            case "supportsResultSetHoldability": return (int)a[0] == ResultSet.CLOSE_CURSORS_AT_COMMIT;
            case "storesUpperCaseIdentifiers": case "supportsTransactions":
            case "supportsMultipleResultSets": case "supportsNonNullableColumns":
            case "supportsColumnAliasing": case "supportsTableCorrelationNames":
            case "supportsDataDefinitionAndDataManipulationTransactions":
            case "allTablesAreSelectable": return true;
            case "getCatalogs":
                List<List<Object>> dbRows = new ArrayList<>();
                for (String db : names("SHOW DATABASES;")) dbRows.add(row(db));
                return result("TABLE_CAT", dbRows, S);
            case "getSchemas": return result("TABLE_SCHEM TABLE_CATALOG", List.of(), S,S);
            case "getTableTypes": return result("TABLE_TYPE", List.of(row("TABLE")), S);
            case "getTables":
                return result("TABLE_CAT TABLE_SCHEM TABLE_NAME TABLE_TYPE REMARKS TYPE_CAT TYPE_SCHEM TYPE_NAME SELF_REFERENCING_COL_NAME REF_GENERATION",
                    tables((String)a[0], (String)a[1], (String)a[2], (String[])a[3]), S,S,S,S,S,S,S,S,S,S);
            case "getColumns":
                return result("TABLE_CAT TABLE_SCHEM TABLE_NAME COLUMN_NAME DATA_TYPE TYPE_NAME COLUMN_SIZE BUFFER_LENGTH DECIMAL_DIGITS NUM_PREC_RADIX NULLABLE REMARKS COLUMN_DEF SQL_DATA_TYPE SQL_DATETIME_SUB CHAR_OCTET_LENGTH ORDINAL_POSITION IS_NULLABLE SCOPE_CATALOG SCOPE_SCHEMA SCOPE_TABLE SOURCE_DATA_TYPE IS_AUTOINCREMENT IS_GENERATEDCOLUMN",
                    columns((String)a[0], (String)a[1], (String)a[2], (String)a[3]), S,S,S,S,I,S,I,I,I,I,I,S,S,I,I,I,I,S,S,S,S,H,S,S);
            case "getPrimaryKeys":
                return result("TABLE_CAT TABLE_SCHEM TABLE_NAME COLUMN_NAME KEY_SEQ PK_NAME",
                    keys((String)a[0], (String)a[1], (String)a[2]), S,S,S,S,H,S);
            case "getTypeInfo":
                List<List<Object>> typeRows = new ArrayList<>();
                for (String type : List.of("INT", "REAL", "TEXT", "VARCHAR", "BOOLEAN")) {
                    int code = sqlType(type);
                    boolean text = code == Types.VARCHAR || code == Types.LONGVARCHAR;
                    typeRows.add(row(type, code, null, text ? "'" : null, text ? "'" : null,
                        code == Types.VARCHAR ? "length" : null, DatabaseMetaData.typeNullable, text,
                        DatabaseMetaData.typeSearchable, false, false, false, null, null, null, null, null,
                        code == Types.INTEGER || code == Types.REAL ? 10 : null));
                }
                return result("TYPE_NAME DATA_TYPE PRECISION LITERAL_PREFIX LITERAL_SUFFIX CREATE_PARAMS NULLABLE CASE_SENSITIVE SEARCHABLE UNSIGNED_ATTRIBUTE FIXED_PREC_SCALE AUTO_INCREMENT LOCAL_TYPE_NAME MINIMUM_SCALE MAXIMUM_SCALE SQL_DATA_TYPE SQL_DATETIME_SUB NUM_PREC_RADIX",
                    typeRows, S,I,I,S,S,S,H,B,H,B,B,B,S,H,H,I,I,I);
            default:
                if (method.getReturnType() == boolean.class) return false;
                if (method.getReturnType() == int.class && name.startsWith("getMax")) return 0;
                if (method.getReturnType() == long.class && name.startsWith("getMax")) return 0L;
                throw new SQLFeatureNotSupportedException(name + " is not supported by VDB JDBC", "0A000");
        }
    }
}
