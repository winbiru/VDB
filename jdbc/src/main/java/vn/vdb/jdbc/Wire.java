package vn.vdb.jdbc;

import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import java.security.cert.CertificateFactory;
import java.sql.*;
import java.util.*;
import javax.net.ssl.*;

final class Wire implements AutoCloseable {
    private static final int LIMIT = 1048576;
    private Socket socket;
    private DataInputStream in;
    private DataOutputStream out;
    private long id;

    Wire(String host, int port, boolean tls, String token, String caFile, int timeout) throws SQLException {
        if (!tls && caFile != null && !caFile.isEmpty()) throw new SQLException("caFile requires TLS", "08001");
        try {
            socket = new Socket();
            socket.connect(new InetSocketAddress(host, port), timeout);
            socket.setSoTimeout(timeout);
            if (tls) {
                SSLSocketFactory factory;
                if (caFile == null || caFile.isEmpty()) factory = (SSLSocketFactory) SSLSocketFactory.getDefault();
                else {
                    KeyStore trust = KeyStore.getInstance(KeyStore.getDefaultType());
                    trust.load(null);
                    try (InputStream cert = new FileInputStream(caFile)) {
                        int i = 0;
                        for (java.security.cert.Certificate c : CertificateFactory.getInstance("X.509").generateCertificates(cert))
                            trust.setCertificateEntry("ca-" + i++, c);
                        if (i == 0) throw new IOException("Empty CA file");
                    }
                    TrustManagerFactory tm = TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm());
                    tm.init(trust);
                    SSLContext context = SSLContext.getInstance("TLS");
                    context.init(null, tm.getTrustManagers(), null);
                    factory = context.getSocketFactory();
                }
                SSLSocket secure = (SSLSocket)factory.createSocket(socket, host, port, true);
                socket = secure;
                SSLParameters params = secure.getSSLParameters();
                params.setEndpointIdentificationAlgorithm("HTTPS");
                params.setProtocols(new String[]{"TLSv1.3", "TLSv1.2"});
                secure.setSSLParameters(params);
                secure.startHandshake();
            }
            in = new DataInputStream(socket.getInputStream());
            out = new DataOutputStream(socket.getOutputStream());
            Map<String,Object> hello = request("hello", Map.of("version", 1, "token", token));
            if (!"hello".equals(hello.get("type")) || !Long.valueOf(1).equals(hello.get("version")))
                throw new SQLException("Unsupported VDB protocol", "08001");
        } catch (SQLException e) {
            close(); throw e;
        } catch (Exception e) {
            close(); throw new SQLException("VDB connection failed: " + e.getMessage(), "08001", e);
        }
    }
    @SuppressWarnings("unchecked")
    synchronized Map<String,Object> request(String type, Map<String,?> fields) throws SQLException {
        if (closed()) throw new SQLException("Connection closed", "08003");
        Map<String,Object> message = new LinkedHashMap<>(fields);
        message.put("type", type); message.put("id", ++id);
        byte[] data;
        try { data = Json.encode(message).getBytes(StandardCharsets.UTF_8); }
        catch (IllegalArgumentException e) { throw new SQLException("Invalid parameter", "22023", e); }
        if (data.length < 1 || data.length > LIMIT) throw new SQLException("Request exceeds frame limit", "22001");
        try {
            out.writeInt(data.length); out.write(data); out.flush();
            int length = in.readInt();
            if (length < 1 || length > LIMIT) throw new IOException("Invalid frame length");
            byte[] bytes = new byte[length]; in.readFully(bytes);
            Map<String,Object> reply = (Map<String,Object>)Json.parse(StandardCharsets.UTF_8.newDecoder().decode(java.nio.ByteBuffer.wrap(bytes)).toString());
            if (!Long.valueOf(id).equals(reply.get("id")) || !(reply.get("ok") instanceof Boolean))
                throw new IOException("Invalid response ID or status");
            if (Boolean.FALSE.equals(reply.get("ok"))) {
                Map<?,?> error = (Map<?,?>)reply.get("error");
                throw new SQLException(error.get("code") + ": " + error.get("message"), String.valueOf(error.get("sqlstate")));
            }
            return reply;
        } catch (IOException | RuntimeException e) {
            close(); throw new SQLNonTransientConnectionException("VDB transport failed: " + e.getMessage(), "08006", e);
        }
    }
    boolean closed() { return socket == null || socket.isClosed(); }
    int timeout() throws SQLException {
        try { return socket.getSoTimeout(); } catch (IOException e) { throw new SQLException(e); }
    }
    void timeout(int value) throws SQLException {
        try { socket.setSoTimeout(value); } catch (IOException | IllegalArgumentException e) { throw new SQLException(e); }
    }
    @Override public void close() {
        if (socket != null) try { socket.close(); } catch (IOException ignored) {}
    }
}
