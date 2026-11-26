package vn.vdb.jdbc;

import java.sql.*;
import java.util.*;
import java.util.logging.Logger;
import java.util.regex.*;

public final class VDBCDriver implements Driver {
    static final String VERSION = "0.1.0";
    private static final Pattern PREFIX = Pattern.compile("(?i)^(?:jdbc:vdb|vdbc:vdb|vdbc)(\\+tls)?://");
    private static final Pattern ADDRESS = Pattern.compile("([A-Za-z0-9_.-]+)(?::([0-9]{1,5}))?(?:/([A-Za-z_][A-Za-z0-9_]*))?");
    static {
        try { DriverManager.registerDriver(new VDBCDriver()); }
        catch (SQLException e) { throw new ExceptionInInitializerError(e); }
    }

    @Override public boolean acceptsURL(String url) { return url != null && PREFIX.matcher(url).find(); }
    @Override public Connection connect(String url, Properties info) throws SQLException {
        if (!acceptsURL(url)) return null;
        Matcher prefix = PREFIX.matcher(url);
        prefix.find();
        Matcher address = ADDRESS.matcher(url.substring(prefix.end()));
        if (!address.matches()) throw new SQLException("Invalid VDB URL", "08001");
        int port = address.group(2) == null ? 8686 : Integer.parseInt(address.group(2));
        if (port < 1 || port > 65535) throw new SQLException("Invalid VDB port", "08001");
        Properties props = info == null ? new Properties() : info;
        String token = props.getProperty("token", "");
        if (token.isEmpty()) token = props.getProperty("password", "");
        if (token.isEmpty()) token = System.getenv("VDB_SERVER_TOKEN");
        if (token == null || token.isEmpty()) throw new SQLException("VDB server token required (password or token property)", "28000");
        String ca = props.getProperty("caFile", System.getenv("VDB_TLS_CA_FILE"));
        int timeout;
        try {
            timeout = Integer.parseInt(props.getProperty("timeoutMs", "30000"));
            if (timeout < 1 || timeout > 300000) throw new NumberFormatException();
        } catch (NumberFormatException e) { throw new SQLException("timeoutMs must be 1..300000", "22023", e); }
        return Jdbc.open(url, address.group(1), port, address.group(3) == null ? "DEFAULT" : address.group(3),
                         prefix.group(1) != null, token, ca, timeout, props.getProperty("user", ""));
    }
    @Override public DriverPropertyInfo[] getPropertyInfo(String url, Properties info) {
        Properties props = info == null ? new Properties() : info;
        DriverPropertyInfo password = new DriverPropertyInfo("password", null);
        password.description = "VDB server token"; password.required = true;
        DriverPropertyInfo timeout = new DriverPropertyInfo("timeoutMs", props.getProperty("timeoutMs", "30000"));
        timeout.description = "Socket timeout in milliseconds";
        DriverPropertyInfo ca = new DriverPropertyInfo("caFile", props.getProperty("caFile"));
        ca.description = "PEM CA certificate for TLS; default Java trust store if omitted";
        return new DriverPropertyInfo[]{password, timeout, ca};
    }
    @Override public int getMajorVersion() { return 0; }
    @Override public int getMinorVersion() { return 1; }
    @Override public boolean jdbcCompliant() { return false; }
    @Override public Logger getParentLogger() { return Logger.getLogger("vn.vdb.jdbc"); }
}
