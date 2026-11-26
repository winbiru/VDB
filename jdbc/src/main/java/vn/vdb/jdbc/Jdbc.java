package vn.vdb.jdbc;

import java.lang.reflect.*;
import java.math.BigDecimal;
import java.sql.*;
import java.util.*;
import java.util.concurrent.Executor;
import java.util.regex.Pattern;

final class Jdbc {
    private static SQLFeatureNotSupportedException unsupported(String method) {
        return new SQLFeatureNotSupportedException(method + " is not supported by VDB JDBC", "0A000");
    }
    private static SQLException error(String message, String state) { return new SQLException(message, state); }
    private static <T> T proxy(Class<T> type, InvocationHandler handler) {
        return type.cast(Proxy.newProxyInstance(Jdbc.class.getClassLoader(), new Class<?>[]{type}, handler));
    }
    abstract static class Handler implements InvocationHandler {
        @Override public final Object invoke(Object self, Method method, Object[] args) throws Throwable {
            String name = method.getName();
            Object[] a = args == null ? new Object[0] : args;
            switch (name) {
                case "toString": return "VDBC " + self.getClass().getInterfaces()[0].getSimpleName();
                case "hashCode": return System.identityHashCode(self);
                case "equals": return self == a[0];
                case "isWrapperFor": return ((Class<?>)a[0]).isInstance(self);
                case "unwrap":
                    if (((Class<?>)a[0]).isInstance(self)) return ((Class<?>)a[0]).cast(self);
                    throw error("Unsupported wrapper", "HY000");
                default: return call(self, method, a);
            }
        }
        abstract Object call(Object self, Method method, Object[] a) throws SQLException;
    }

    static Connection open(String url, String host, int port, String catalog, boolean tls,
                           String token, String ca, int timeout, String user) throws SQLException {
        Wire wire = new Wire(host, port, tls, token, ca, timeout);
        try {
            Session session = new Session(wire, url, user);
            session.select(catalog);
            session.connection = proxy(Connection.class, session);
            return session.connection;
        } catch (SQLException e) { wire.close(); throw e; }
    }

    @SuppressWarnings("unchecked")
    private static List<Map<String,Object>> results(Map<String,Object> response) throws SQLException {
        if (!"result".equals(response.get("type")) || !(response.get("results") instanceof List))
            throw error("Malformed VDB query result", "HY000");
        return (List<Map<String,Object>>)response.get("results");
    }
    static final class Session extends Handler {
        final Wire wire;
        final String url, user;
        Connection connection;
        String catalog = "DEFAULT";
        boolean autoCommit = true, transaction;
        final Set<SqlStatement> statements = new HashSet<>();

        Session(Wire wire, String url, String user) { this.wire = wire; this.url = url; this.user = user; }
        void check() throws SQLException { if (wire.closed()) throw error("Connection closed", "08003"); }
        void select(String name) throws SQLException {
            check();
            if (name == null || !name.matches("[A-Za-z_][A-Za-z0-9_]*")) throw error("Invalid database name", "42000");
            Map<String,Object> reply = wire.request("use_database", Map.of("database", name));
            catalog = (String)reply.get("database");
        }
        void beginIfNeeded() throws SQLException {
            if (!autoCommit && !transaction) {
                wire.request("begin", Map.of());
                transaction = true;
            }
        }
        void finish(String action) throws SQLException {
            check();
            if (autoCommit) throw error("Auto-commit enabled", "25000");
            if (!transaction) return;
            try {
                wire.request(action, Map.of());
                transaction = false;
            } catch (SQLException e) {
                if (wire.closed() || e.getMessage().startsWith("TRANSACTION_CONFLICT:")) transaction = false;
                throw e;
            }
        }
        synchronized List<Map<String,Object>> query(String sql, List<Object> params) throws SQLException {
            check();
            if (sql == null || sql.trim().isEmpty()) throw error("SQL is empty", "42000");
            beginIfNeeded();
            Map<String,Object> fields = new HashMap<>();
            fields.put("sql", sql);
            if (params != null) fields.put("params", params);
            return results(wire.request("query", fields));
        }
        void close() {
            for (SqlStatement s : new ArrayList<>(statements)) s.close();
            if (!wire.closed()) {
                try { wire.request("close", Map.of()); } catch (SQLException ignored) {}
                finally { wire.close(); }
            }
        }
        @Override synchronized Object call(Object self, Method m, Object[] a) throws SQLException {
            String name = m.getName();
            switch (name) {
                case "close": close(); return null;
                case "isClosed": return wire.closed();
                case "isValid":
                    if ((int)a[0] < 0) throw error("Invalid timeout", "HY092");
                    if (wire.closed()) return false;
                    int old = wire.timeout();
                    try {
                        if ((int)a[0] > 0) wire.timeout((int)Math.min(Integer.MAX_VALUE, (long)(int)a[0] * 1000));
                        return "pong".equals(wire.request("ping", Map.of()).get("type"));
                    } catch (SQLException e) { return false; }
                    finally { if (!wire.closed()) wire.timeout(old); }
                case "abort": wire.close(); close(); return null;
                case "setClientInfo": throw new SQLClientInfoException();
            }
            check();
            switch (name) {
                case "createStatement":
                case "prepareStatement":
                    boolean prepared = name.equals("prepareStatement");
                    int offset = prepared ? 1 : 0;
                    if (a.length > offset) {
                        if (a.length < offset + 2 ||
                            (int)a[offset] != ResultSet.TYPE_FORWARD_ONLY ||
                            (int)a[offset+1] != ResultSet.CONCUR_READ_ONLY ||
                            (a.length > offset+2 && (int)a[offset+2] != ResultSet.CLOSE_CURSORS_AT_COMMIT))
                            throw unsupported(name);
                    }
                    SqlStatement statement = new SqlStatement(this, prepared ? (String)a[0] : null);
                    statements.add(statement);
                    return prepared ? proxy(PreparedStatement.class, statement) : proxy(Statement.class, statement);
                case "nativeSQL": return a[0];
                case "getAutoCommit": return autoCommit;
                case "setAutoCommit":
                    if ((boolean)a[0] && !autoCommit) finish("commit");
                    autoCommit = (boolean)a[0]; return null;
                case "commit": finish("commit"); return null;
                case "rollback":
                    if (a.length != 0) throw unsupported(name);
                    finish("rollback"); return null;
                case "getCatalog": return catalog;
                case "setCatalog": select((String)a[0]); return null;
                case "getSchema": return null;
                case "setSchema": if (a[0] != null && !a[0].equals("")) throw unsupported(name); return null;
                case "getMetaData": return proxy(DatabaseMetaData.class, new Metadata(this));
                case "getTransactionIsolation": return Connection.TRANSACTION_REPEATABLE_READ;
                case "setTransactionIsolation":
                    if ((int)a[0] != Connection.TRANSACTION_REPEATABLE_READ) throw unsupported(name);
                    return null;
                case "isReadOnly": return false;
                case "setReadOnly": if ((boolean)a[0]) throw unsupported(name); return null;
                case "getHoldability": return ResultSet.CLOSE_CURSORS_AT_COMMIT;
                case "setHoldability":
                    if ((int)a[0] != ResultSet.CLOSE_CURSORS_AT_COMMIT) throw unsupported(name);
                    return null;
                case "getWarnings": return null;
                case "clearWarnings": return null;
                case "getNetworkTimeout": return wire.timeout();
                case "setNetworkTimeout": wire.timeout((int)a[1]); return null;
                case "getTypeMap": return Collections.emptyMap();
                case "setTypeMap": if (!((Map<?,?>)a[0]).isEmpty()) throw unsupported(name); return null;
                case "getClientInfo": return a.length == 0 ? new Properties() : null;
                default: throw unsupported(name);
            }
        }
    }

    static int placeholders(String sql) {
        boolean quote = false, comment = false;
        int count = 0;
        for (int i = 0; i < sql.length(); i++) {
            char c = sql.charAt(i);
            if (comment) { if (c == '\n' || c == '\r') comment = false; }
            else if (c == '\'') {
                if (quote && i+1 < sql.length() && sql.charAt(i+1) == '\'') i++;
                else quote = !quote;
            } else if (!quote && c == '-' && i+1 < sql.length() && sql.charAt(i+1) == '-') {
                comment = true; i++;
            } else if (!quote && c == '?') count++;
        }
        return count;
    }
    static final class SqlStatement extends Handler {
        final Session session;
        final String prepared;
        final Object[] parameters;
        final BitSet bound = new BitSet();
        List<Map<String,Object>> results = Collections.emptyList();
        int current = -1, maxRows, fetchSize, queryTimeout;
        boolean closed, poolable, closeOnCompletion;
        ResultSet resultSet;

        SqlStatement(Session session, String prepared) {
            this.session = session; this.prepared = prepared;
            parameters = new Object[prepared == null ? 0 : placeholders(prepared)];
        }
        void check() throws SQLException {
            session.check();
            if (closed) throw error("Statement closed", "HY010");
        }
        void closeResult() {
            if (resultSet != null) {
                try { resultSet.close(); } catch (SQLException ignored) {}
                resultSet = null;
            }
        }
        void close() { closed = true; closeResult(); session.statements.remove(this); }
        Map<String,Object> item() { return current >= 0 && current < results.size() ? results.get(current) : null; }
        boolean hasRows() {
            Map<String,Object> item = item();
            return item != null && item.get("columns") instanceof List && !((List<?>)item.get("columns")).isEmpty();
        }
        int updateCount() {
            Map<String,Object> item = item();
            if (item == null || hasRows()) return -1;
            Object value = item.get("affected_rows");
            return value instanceof Number ? ((Number)value).intValue() : 0;
        }
        boolean run(Object[] args) throws SQLException {
            if (prepared == null && (args.length != 1 || !(args[0] instanceof String))) throw unsupported("execute overload");
            if (prepared != null && args.length != 0) throw unsupported("execute SQL on PreparedStatement");
            if (prepared != null && bound.cardinality() != parameters.length) throw error("Missing parameter", "07001");
            closeResult(); results = Collections.emptyList(); current = -1;
            int previous = session.wire.timeout();
            try {
                if (queryTimeout > 0) session.wire.timeout((int)Math.min(Integer.MAX_VALUE, queryTimeout * 1000L));
                results = session.query(prepared == null ? (String)args[0] : prepared,
                                        prepared == null ? null : Arrays.asList(parameters));
            } finally { if (!session.wire.closed()) session.wire.timeout(previous); }
            current = 0;
            return hasRows();
        }
        void bind(int index, Object value) throws SQLException {
            if (index < 1 || index > parameters.length) throw error("Invalid parameter index", "07009");
            if (value instanceof java.util.Date) value = value.toString();
            if (value != null && !(value instanceof String || value instanceof Number || value instanceof Boolean))
                throw unsupported("parameter type " + value.getClass().getSimpleName());
            parameters[index-1] = value; bound.set(index-1);
        }
        @Override Object call(Object self, Method m, Object[] a) throws SQLException {
            String name = m.getName();
            if (name.equals("close")) { close(); return null; }
            if (name.equals("isClosed")) return closed || session.wire.closed();
            check();
            switch (name) {
                case "execute": return run(a);
                case "executeQuery":
                    if (!run(a)) throw error("SQL did not produce rows", "02000");
                    return call(self, getMethod(Statement.class, "getResultSet"), new Object[0]);
                case "executeUpdate":
                    if (run(a)) throw error("SQL produced rows", "0100E");
                    return updateCount();
                case "executeLargeUpdate":
                    if (run(a)) throw error("SQL produced rows", "0100E");
                    return (long)updateCount();
                case "getResultSet":
                    if (!hasRows()) return null;
                    if (resultSet == null) resultSet = Rows.from(item(), (Statement)self, maxRows);
                    return resultSet;
                case "getUpdateCount": return updateCount();
                case "getLargeUpdateCount": return (long)updateCount();
                case "getMoreResults":
                    if (a.length > 0 && (int)a[0] == Statement.KEEP_CURRENT_RESULT) throw unsupported(name);
                    closeResult(); current++; return hasRows();
                case "getConnection": return session.connection;
                case "clearParameters": bound.clear(); Arrays.fill(parameters, null); return null;
                case "setNull": bind((int)a[0], null); return null;
                case "setString": case "setNString": case "setBoolean": case "setByte":
                case "setShort": case "setInt": case "setLong": case "setFloat": case "setDouble":
                case "setBigDecimal": case "setDate": case "setTime": case "setTimestamp":
                case "setObject": bind((int)a[0], a[1]); return null;
                case "getParameterMetaData": return proxy(ParameterMetaData.class, new Handler() {
                    @Override Object call(Object s, Method method, Object[] args) throws SQLException {
                        if (method.getName().equals("getParameterCount")) return parameters.length;
                        if (args.length == 0 || (int)args[0] < 1 || (int)args[0] > parameters.length) throw error("Invalid parameter", "07009");
                        switch (method.getName()) {
                            case "getParameterType": return Types.OTHER;
                            case "getParameterTypeName": return "UNKNOWN";
                            case "getParameterClassName": return Object.class.getName();
                            case "getParameterMode": return ParameterMetaData.parameterModeIn;
                            case "isNullable": return ParameterMetaData.parameterNullableUnknown;
                            case "isSigned": return false;
                            case "getPrecision": case "getScale": return 0;
                            default: throw unsupported(method.getName());
                        }
                    }
                });
                case "getMetaData": return resultSet == null ? null : resultSet.getMetaData();
                case "setMaxRows": maxRows = nonnegative((int)a[0]); return null;
                case "getMaxRows": return maxRows;
                case "setLargeMaxRows":
                    if ((long)a[0] > Integer.MAX_VALUE || (long)a[0] < 0) throw error("Invalid max rows", "HY092");
                    maxRows = (int)(long)a[0]; return null;
                case "getLargeMaxRows": return (long)maxRows;
                case "setFetchSize": fetchSize = nonnegative((int)a[0]); return null;
                case "getFetchSize": return fetchSize;
                case "setQueryTimeout": queryTimeout = nonnegative((int)a[0]); return null;
                case "getQueryTimeout": return queryTimeout;
                case "setFetchDirection": if ((int)a[0] != ResultSet.FETCH_FORWARD) throw unsupported(name); return null;
                case "getFetchDirection": return ResultSet.FETCH_FORWARD;
                case "getResultSetType": return ResultSet.TYPE_FORWARD_ONLY;
                case "getResultSetConcurrency": return ResultSet.CONCUR_READ_ONLY;
                case "getResultSetHoldability": return ResultSet.CLOSE_CURSORS_AT_COMMIT;
                case "getWarnings": return null;
                case "clearWarnings": case "setEscapeProcessing": return null;
                case "setPoolable": poolable = (boolean)a[0]; return null;
                case "isPoolable": return poolable;
                case "closeOnCompletion": throw unsupported(name);
                case "isCloseOnCompletion": return false;
                case "getMaxFieldSize": return 0;
                case "setMaxFieldSize": if ((int)a[0] != 0) throw unsupported(name); return null;
                case "getGeneratedKeys": return Rows.make(List.of("GENERATED_KEY"), List.of(), (Statement)self);
                default: throw unsupported(name);
            }
        }
    }
    private static Method getMethod(Class<?> type, String name) {
        try { return type.getMethod(name); } catch (NoSuchMethodException e) { throw new AssertionError(e); }
    }
    private static int nonnegative(int value) throws SQLException {
        if (value < 0) throw error("Negative setting", "HY092"); return value;
    }

    static final class Rows extends Handler {
        final List<String> columns;
        final List<List<Object>> rows;
        final Statement statement;
        final int[] types;
        int cursor = -1;
        boolean closed, wasNull;
        int fetchSize;
        Rows(List<String> columns, List<List<Object>> rows, Statement statement, int[] declared) {
            this.columns = columns; this.rows = rows; this.statement = statement;
            types = declared == null ? new int[columns.size()] : declared.clone();
            if (declared == null) for (int i = 0; i < types.length; i++) {
                types[i] = Types.VARCHAR;
                for (List<Object> row : rows) {
                    Object v = row.get(i);
                    if (v != null) {
                        types[i] = v instanceof Boolean ? Types.BOOLEAN : v instanceof Long ? Types.BIGINT :
                                   v instanceof Number ? Types.DECIMAL : Types.VARCHAR;
                        break;
                    }
                }
            }
        }
        @SuppressWarnings("unchecked")
        static ResultSet from(Map<String,Object> item, Statement statement, int maxRows) throws SQLException {
            List<String> columns = (List<String>)item.get("columns");
            List<List<Object>> rows = (List<List<Object>>)item.get("rows");
            if (columns == null || rows == null) throw error("Invalid result", "HY000");
            for (List<Object> row : rows) if (row.size() != columns.size()) throw error("Invalid result width", "HY000");
            if (maxRows > 0 && rows.size() > maxRows) rows = rows.subList(0, maxRows);
            return make(columns, rows, statement);
        }
        static ResultSet make(List<String> columns, List<List<Object>> rows, Statement statement) {
            return proxy(ResultSet.class, new Rows(columns, rows, statement, null));
        }
        static ResultSet make(List<String> columns, List<List<Object>> rows, int[] types) {
            return proxy(ResultSet.class, new Rows(columns, rows, null, types));
        }
        int index(Object field) throws SQLException {
            if (field instanceof Integer) {
                int i = (int)field - 1;
                if (i >= 0 && i < columns.size()) return i;
            } else for (int i = 0; i < columns.size(); i++)
                if (columns.get(i).equalsIgnoreCase(String.valueOf(field))) return i;
            throw error("Unknown column " + field, "42S22");
        }
        Object value(Object field) throws SQLException {
            if (cursor < 0 || cursor >= rows.size()) throw error("Cursor not on a row", "24000");
            Object value = rows.get(cursor).get(index(field)); wasNull = value == null; return value;
        }
        static BigDecimal number(Object v) throws SQLException {
            if (v == null) return BigDecimal.ZERO;
            if (v instanceof Boolean) return (boolean)v ? BigDecimal.ONE : BigDecimal.ZERO;
            try { return new BigDecimal(v.toString()); } catch (NumberFormatException e) { throw error("Invalid numeric conversion", "22018"); }
        }
        static boolean flag(Object v) {
            return v != null && (Boolean.TRUE.equals(v) || "true".equalsIgnoreCase(v.toString()) ||
                                (v instanceof Number && ((Number)v).doubleValue() != 0) || "1".equals(v.toString()));
        }
        Object convert(Object value, Class<?> type) throws SQLException {
            if (value == null || type.isInstance(value)) return value;
            if (type == String.class) return value.toString();
            if (type == Boolean.class || type == boolean.class) return flag(value);
            if (type == Integer.class || type == int.class) return number(value).intValue();
            if (type == Long.class || type == long.class) return number(value).longValue();
            if (type == Double.class || type == double.class) return number(value).doubleValue();
            if (type == BigDecimal.class) return number(value);
            try {
                if (type == java.sql.Date.class) return java.sql.Date.valueOf(value.toString());
                if (type == Time.class) return Time.valueOf(value.toString());
                if (type == Timestamp.class) return Timestamp.valueOf(value.toString());
            } catch (IllegalArgumentException e) { throw error("Invalid date/time conversion", "22007"); }
            throw unsupported("getObject " + type.getName());
        }
        @Override Object call(Object self, Method m, Object[] a) throws SQLException {
            String name = m.getName();
            if (name.equals("close")) { closed = true; return null; }
            if (name.equals("isClosed")) return closed;
            if (closed) throw error("ResultSet closed", "HY010");
            switch (name) {
                case "next": if (cursor < rows.size()) cursor++; return cursor < rows.size();
                case "findColumn": return index(a[0])+1;
                case "wasNull": return wasNull;
                case "getObject":
                    Object v = value(a[0]);
                    if (a.length == 1) return v;
                    if (a[1] instanceof Class<?>) return convert(v, (Class<?>)a[1]);
                    throw unsupported(name);
                case "getString": case "getNString": return Objects.toString(value(a[0]), null);
                case "getBoolean": return flag(value(a[0]));
                case "getByte": return number(value(a[0])).byteValue();
                case "getShort": return number(value(a[0])).shortValue();
                case "getInt": return number(value(a[0])).intValue();
                case "getLong": return number(value(a[0])).longValue();
                case "getFloat": return number(value(a[0])).floatValue();
                case "getDouble": return number(value(a[0])).doubleValue();
                case "getBigDecimal": Object n = value(a[0]); return n == null ? null : number(n);
                case "getDate": return convert(value(a[0]), java.sql.Date.class);
                case "getTime": return convert(value(a[0]), Time.class);
                case "getTimestamp": return convert(value(a[0]), Timestamp.class);
                case "getBytes": String str = Objects.toString(value(a[0]), null); return str == null ? null : str.getBytes(java.nio.charset.StandardCharsets.UTF_8);
                case "getMetaData": return proxy(ResultSetMetaData.class, new Handler() {
                    @Override Object call(Object s, Method method, Object[] args) throws SQLException {
                        String key = method.getName();
                        if (key.equals("getColumnCount")) return columns.size();
                        int col = index(args[0]), type = types[col];
                        switch (key) {
                            case "getColumnName": case "getColumnLabel": return columns.get(col);
                            case "getColumnType": return type;
                            case "getColumnTypeName": return JDBCType.valueOf(type).getName();
                            case "getColumnClassName":
                                if (type == Types.BOOLEAN) return Boolean.class.getName();
                                if (type == Types.BIGINT) return Long.class.getName();
                                if (type == Types.INTEGER) return Integer.class.getName();
                                if (type == Types.SMALLINT) return Short.class.getName();
                                if (type == Types.DECIMAL) return BigDecimal.class.getName();
                                return String.class.getName();
                            case "isNullable": return ResultSetMetaData.columnNullableUnknown;
                            case "isSigned": return type == Types.BIGINT || type == Types.INTEGER || type == Types.SMALLINT || type == Types.DECIMAL;
                            case "isReadOnly": return true;
                            case "isCaseSensitive": return type == Types.VARCHAR;
                            case "isSearchable": return true;
                            case "isAutoIncrement": case "isCurrency": case "isWritable": case "isDefinitelyWritable": return false;
                            case "getCatalogName": case "getSchemaName": case "getTableName": return "";
                            case "getPrecision": case "getScale": case "getColumnDisplaySize": return 0;
                            default: throw unsupported(key);
                        }
                    }
                });
                case "getStatement": return statement;
                case "getRow": return cursor < 0 || cursor >= rows.size() ? 0 : cursor+1;
                case "isBeforeFirst": return !rows.isEmpty() && cursor < 0;
                case "isAfterLast": return !rows.isEmpty() && cursor >= rows.size();
                case "isFirst": return !rows.isEmpty() && cursor == 0;
                case "isLast": return !rows.isEmpty() && cursor == rows.size()-1;
                case "getType": return ResultSet.TYPE_FORWARD_ONLY;
                case "getConcurrency": return ResultSet.CONCUR_READ_ONLY;
                case "getHoldability": return ResultSet.CLOSE_CURSORS_AT_COMMIT;
                case "getFetchDirection": return ResultSet.FETCH_FORWARD;
                case "setFetchDirection": if ((int)a[0] != ResultSet.FETCH_FORWARD) throw unsupported(name); return null;
                case "getFetchSize": return fetchSize;
                case "setFetchSize": fetchSize = nonnegative((int)a[0]); return null;
                case "getWarnings": return null;
                case "clearWarnings": return null;
                case "rowUpdated": case "rowInserted": case "rowDeleted": return false;
                default: throw unsupported(name);
            }
        }
    }
}
