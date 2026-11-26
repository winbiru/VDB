import java.sql.*;
import java.util.Properties;

public final class JdbcSmoke {
    private static void check(boolean ok, String message) {
        if (!ok) throw new AssertionError(message);
    }
    public static void main(String[] args) throws Exception {
        Properties props = new Properties();
        props.setProperty("password", System.getenv("VDB_SERVER_TOKEN"));
        props.setProperty("timeoutMs", "300000");
        if (args.length > 1) props.setProperty("caFile", args[1]);
        check(DriverManager.getDriver(args[0]).getClass().getName().equals("vn.vdb.jdbc.VDBCDriver"), "driver discovery");
        try (Connection c = DriverManager.getConnection(args[0], props);
             Statement s = c.createStatement()) {
            check(c.isValid(10), "ping");
            s.executeUpdate("CREATE DATABASE demo;");
            c.setCatalog("demo");
            s.executeUpdate("CREATE TABLE names (id INT PRIMARY KEY, label TEXT);");
            try (PreparedStatement p = c.prepareStatement("INSERT INTO names VALUES (?, ?);")) {
                p.setInt(1, 1); p.setString(2, "Trà 🚀 O'Reilly");
                check(p.executeUpdate() == 1, "insert count");
                p.setInt(1, 2); p.setNull(2, Types.VARCHAR);
                check(p.executeUpdate() == 1, "null insert");
            }
            try (ResultSet r = s.executeQuery("SELECT id, label FROM names ORDER BY id;")) {
                check(r.getMetaData().getColumnCount() == 2, "result columns");
                check(r.next() && r.getInt(1) == 1 && r.getString("LABEL").equals("Trà 🚀 O'Reilly"), "Unicode row");
                check(r.next() && r.getInt(1) == 2 && r.getString(2) == null && r.wasNull(), "null row");
                check(!r.next(), "end of result");
            }
            // Database browsers open a separate metadata connection.
            if (args[0].startsWith("jdbc:vdb://")) {
                Properties metadataProps = new Properties();
                metadataProps.putAll(props);
                metadataProps.setProperty("timeoutMs", "5000");
                try (Connection metadata = DriverManager.getConnection(args[0], metadataProps);
                     ResultSet tables = metadata.getMetaData().getTables("DEMO", null, "%", new String[]{"TABLE"})) {
                    check(tables.next() && tables.getString("TABLE_NAME").equals("NAMES"), "second connection metadata");
                    check(c.isValid(5), "first connection remains active");
                }
            }
            DatabaseMetaData m = c.getMetaData();
            try (ResultSet r = m.getCatalogs()) {
                boolean demo = false;
                while (r.next()) demo |= r.getString("TABLE_CAT").equals("DEMO");
                check(demo, "catalog metadata");
            }
            try (ResultSet r = m.getTables("DEMO", null, "%", new String[]{"TABLE"})) {
                check(r.next() && r.getString("TABLE_NAME").equals("NAMES"), "table metadata");
            }
            try (ResultSet r = m.getColumns("DEMO", null, "NAMES", "%")) {
                check(r.next() && r.getString("COLUMN_NAME").equals("ID") && r.getInt("DATA_TYPE") == Types.INTEGER, "column metadata");
                check(r.next() && r.getString("COLUMN_NAME").equals("LABEL"), "second column metadata");
            }
            try (ResultSet r = m.getPrimaryKeys("DEMO", null, "NAMES")) {
                check(r.next() && r.getString("COLUMN_NAME").equals("ID"), "primary key metadata");
            }
            c.setAutoCommit(false);
            s.executeUpdate("INSERT INTO names VALUES (3, 'rollback');");
            c.rollback();
            try (ResultSet r = s.executeQuery("SELECT id FROM names WHERE id = 3;")) { check(!r.next(), "rollback"); }
            s.executeUpdate("INSERT INTO names VALUES (4, 'commit');");
            c.commit();
            c.setAutoCommit(true);
            try (ResultSet r = s.executeQuery("SELECT id FROM names WHERE id = 4;")) { check(r.next(), "commit"); }
            try { s.execute("INVALID SQL;"); throw new AssertionError("invalid SQL accepted"); }
            catch (SQLException expected) { check(expected.getSQLState() != null, "SQLSTATE"); }
        }
        System.out.println("VDBC JDBC integration PASS (" + args[0] + ")");
    }
}
