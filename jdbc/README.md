# VDBC JDBC adapter

Build with JDK 17 or later (Java 11 class file target) using
make release-vdbc-jdbc. The standalone JAR is in dist/.

DBeaver Generic driver settings:

- Class: vn.vdb.jdbc.VDBCDriver
- URL template: jdbc:vdb://{host}:{port}/{database}
- Default port: 8686
- Default database: DEFAULT
- User: blank (VDB uses a server token, with no per-user authentication)
- Password: the VDB server token
- Libraries: vdbc-jdbc-0.1.0.jar

For verified TLS use jdbc:vdb+tls://localhost:8686/DEFAULT and set the
driver property caFile to the PEM CA path when a private CA is used.
The Java trust store is used otherwise. Native Ed25519 TLS requires a
Java runtime with Ed25519 support (JDK 17+ recommended).
The timeoutMs driver property defaults to 30000 and accepts 1..300000.
Raw TCP is intended only for isolated development networks.

This initial adapter supports statements, positional prepared parameters,
materialized forward-only result sets, catalog/table/column/primary-key
metadata and transactions. Unsupported JDBC features raise
SQLFeatureNotSupportedException. The TCP server supports multiple open connections, including DBeaver's
separate metadata connection. The experimental native TLS listener still
serves one connection at a time.
Result column types for ordinary SQL queries are inferred from returned
JSON values because the wire protocol does not supply their declared types.
The native V++ SDK remains available separately.
