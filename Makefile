VPP ?= $(or $(wildcard $(HOME)/V++/VPP),$(shell command -v vpp 2>/dev/null))
BUILD := build/vdb-engine
SOURCES := $(shell find src -type f -name '*.vi')
# Rebuild native executables when the pinned V++ revision changes.
$(BUILD) build/vdb-studio build/vdb-server build/vdb-native-client-example build/vdb-native-params-test build/vdbc-offline build/vdbc-integration build/vdbc-application build/vdb-server-wire-bytes build/vdb-benchmark-join: distribution/VPP_REVISION
.DEFAULT_GOAL := all
MAC_APP := build/VDB Studio.app
MAC_BIN := build/VDB\ Studio.app/Contents/MacOS/vdb-studio-macos

.PHONY: all test test-constants studio clean
all: $(BUILD)

$(BUILD): $(SOURCES)
	mkdir -p build
	"$(VPP)" build src/chinh.vi -o "$@"

build/vdb-studio: studio/server.vi $(wildcard driver/*.vi)
	mkdir -p build
	"$(VPP)" build studio/server.vi -o "$@"

build/vdb-server: server/server.vi server/session.vi
	mkdir -p build
	"$(VPP)" build server/server.vi -o "$@"

build/vdb-native-client-example: examples/vdb_native_client.vi driver/vdb_client.vi
	mkdir -p build
	"$(VPP)" build examples/vdb_native_client.vi -o "$@"

build/vdb-native-params-test: tests/native_server_params.vi driver/vdb_client.vi
	mkdir -p build
	"$(VPP)" build tests/native_server_params.vi -o "$@"

build/vdbc-offline: tests/vdbc_offline.vi driver/vdbc.vi driver/vdb_client.vi driver/vdbc_exception.vi driver/vdbc_result.vi driver/vdbc_metadata.vi
	mkdir -p build
	"$(VPP)" build tests/vdbc_offline.vi -o "$@"

build/vdbc-integration: tests/vdbc_integration.vi driver/vdbc.vi driver/vdb_client.vi driver/vdbc_exception.vi driver/vdbc_result.vi driver/vdbc_metadata.vi
	mkdir -p build
	"$(VPP)" build tests/vdbc_integration.vi -o "$@"

build/vdbc-application: examples/vdbc_application.vi driver/vdbc.vi driver/vdb_client.vi driver/vdbc_exception.vi driver/vdbc_result.vi driver/vdbc_metadata.vi
	mkdir -p build
	"$(VPP)" build examples/vdbc_application.vi -o "$@"

$(MAC_BIN): studio/macos_arm64.S studio/Info.plist VERSION
	mkdir -p "$(MAC_APP)/Contents/MacOS"
	cp studio/Info.plist "$(MAC_APP)/Contents/Info.plist"
	/usr/libexec/PlistBuddy -c "Set :CFBundleShortVersionString $$(cat VERSION)" "$(MAC_APP)/Contents/Info.plist"
	/usr/libexec/PlistBuddy -c "Set :CFBundleVersion $$(cat VERSION)" "$(MAC_APP)/Contents/Info.plist"
	clang -arch arm64 studio/macos_arm64.S -framework Cocoa -framework WebKit -o "$@"

.PHONY: studio-macos
studio-macos: $(MAC_BIN) $(BUILD) build/vdb-studio build/vdb-server server/transaction.sh studio/launch-macos studio/index.html studio/serve studio/VDB.icns studio/LICENSE-VPP vdb VERSION
	mkdir -p "$(MAC_APP)/Contents/Resources/build" "$(MAC_APP)/Contents/Resources/studio" "$(MAC_APP)/Contents/Resources/server"
	cp studio/VDB.icns studio/LICENSE-VPP "$(MAC_APP)/Contents/Resources/"
	cp vdb VERSION "$(MAC_APP)/Contents/Resources/"
	cp $(BUILD) build/vdb-studio build/vdb-server "$(MAC_APP)/Contents/Resources/build/"
	cp studio/index.html studio/serve "$(MAC_APP)/Contents/Resources/studio/"
	cp server/transaction.sh "$(MAC_APP)/Contents/Resources/server/"
	cp studio/launch-macos "$(MAC_APP)/Contents/MacOS/launch-vdb-studio"
	chmod +x "$(MAC_APP)/Contents/MacOS/launch-vdb-studio"

studio: all build/vdb-studio
	./vdb studio

test-constants:
	python3 tests/check_constants.py

test: test-constants all
	./tests/test.sh

.PHONY: benchmark-joins
build/vdb-benchmark-join: $(SOURCES)
	mkdir -p build
	"$(VPP)" build src/benchmark_join.vi -o "$@"

benchmark-joins: build/vdb-benchmark-join
	python3 tests/benchmark_joins.py "$<"

.PHONY: test-studio test-studio-state test-server test-server-offline
test-studio: all build/vdb-studio build/vdb-server
	python3 tests/studio_api.py

test-studio-state:
	node tests/studio_state.js

build/vdb-server-wire-bytes: tests/server_wire_bytes.vi driver/vdb_client.vi server/session.vi
	mkdir -p build
	"$(VPP)" build tests/server_wire_bytes.vi -o "$@"

test-server-offline: build/vdb-server-wire-bytes build/vdb-native-client-example build/vdbc-offline
	./build/vdb-server-wire-bytes
	./build/vdbc-offline
	python3 tests/server_protocol.py --offline

test-server: all build/vdb-server build/vdb-server-wire-bytes build/vdb-native-client-example build/vdb-native-params-test build/vdbc-offline build/vdbc-integration build/vdbc-application
	./build/vdb-server-wire-bytes
	./build/vdbc-offline
	python3 tests/server_protocol.py

clean:
	rm -f "$(BUILD)" build/vdb-studio build/vdb-server build/vdb-server-wire-bytes build/vdb-native-client-example build/vdb-native-params-test build/vdbc-offline build/vdbc-integration build/vdbc-application
	rm -rf "$(MAC_APP)"

.PHONY: release release-vdb release-vdbc test-release test-release-vdb test-release-vdbc
release: release-vdb release-vdbc
release-vdb: all build/vdb-studio build/vdb-server
	./distribution/package.sh
release-vdbc:
	./distribution/package-vdbc.sh
test-release: test-release-vdb test-release-vdbc
test-release-vdb: release-vdb
	./tests/distribution.sh
test-release-vdbc: release-vdbc
	./tests/vdbc_distribution.sh "$(VPP)"

.PHONY: release-vdbc-jdbc
release-vdbc-jdbc:
	./jdbc/build.sh

.PHONY: release-vdbc-var
release-vdbc-var:
	python3 distribution/package-vdbc-var.py
