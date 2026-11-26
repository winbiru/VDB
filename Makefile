VPP ?= $(or $(wildcard $(HOME)/V++/VPP),$(shell command -v vpp 2>/dev/null))
BUILD := build/vdb-engine
SOURCES := $(shell find src -type f -name '*.vi')
DRIVER_SOURCES := $(wildcard driver/*.vi)
SERVER_SOURCES := $(wildcard server/*.vi)
VPP_TOOLCHAIN_INPUTS ?=
BUILD_INPUTS := Makefile distribution/build-native.py distribution/toolchain-stamp.py distribution/VPP_REVISION build/.toolchain-stamp
# $^ includes all prerequisites, even those declared by another rule.
BUILD_NATIVE = python3 distribution/build-native.py "$@" $^ -- "$(VPP)" build
.DEFAULT_GOAL := all
MAC_APP := build/VDB Studio.app
MAC_BIN := build/VDB\ Studio.app/Contents/MacOS/vdb-studio-macos

.PHONY: all test test-constants studio clean
all: $(BUILD)

.PHONY: FORCE
build/.toolchain-stamp: FORCE
	@python3 distribution/toolchain-stamp.py "$@" "$(VPP)" $(VPP_TOOLCHAIN_INPUTS)

$(BUILD): $(SOURCES) $(BUILD_INPUTS)
	$(BUILD_NATIVE) src/chinh.vi

build/vdb-studio: studio/server.vi $(DRIVER_SOURCES) $(BUILD_INPUTS)
	$(BUILD_NATIVE) studio/server.vi

build/vdb-server: server/server.vi $(SERVER_SOURCES) $(BUILD_INPUTS)
	$(BUILD_NATIVE) server/server.vi

build/vdb-native-client-example: examples/vdb_native_client.vi driver/vdb_client.vi $(BUILD_INPUTS)
	$(BUILD_NATIVE) examples/vdb_native_client.vi

build/vdb-native-params-test: tests/native_server_params.vi driver/vdb_client.vi $(BUILD_INPUTS)
	$(BUILD_NATIVE) tests/native_server_params.vi

build/vdbc-offline: tests/vdbc_offline.vi $(DRIVER_SOURCES) $(BUILD_INPUTS)
	$(BUILD_NATIVE) tests/vdbc_offline.vi

build/vdbc-integration: tests/vdbc_integration.vi $(DRIVER_SOURCES) $(BUILD_INPUTS)
	$(BUILD_NATIVE) tests/vdbc_integration.vi

build/vdbc-application: examples/vdbc_application.vi $(DRIVER_SOURCES) $(BUILD_INPUTS)
	$(BUILD_NATIVE) examples/vdbc_application.vi

$(MAC_BIN): studio/macos_arm64.S studio/Info.plist VERSION
	mkdir -p "$(MAC_APP)/Contents/MacOS"
	cp studio/Info.plist "$(MAC_APP)/Contents/Info.plist"
	/usr/libexec/PlistBuddy -c "Set :CFBundleShortVersionString $$(cat VERSION)" "$(MAC_APP)/Contents/Info.plist"
	/usr/libexec/PlistBuddy -c "Set :CFBundleVersion $$(cat VERSION)" "$(MAC_APP)/Contents/Info.plist"
	clang -arch arm64 studio/macos_arm64.S -framework Cocoa -framework WebKit -o "$@"

.PHONY: studio-macos
studio-desktop: $(MAC_BIN) $(BUILD) build/vdb-studio

.PHONY: studio-desktop
studio-macos: studio-desktop $(BUILD) build/vdb-studio build/vdb-server server/transaction.sh studio/launch-macos studio/index.html studio/serve studio/VDB.icns studio/LICENSE-VPP vdb VERSION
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

.PHONY: test-reference test-storage test-build benchmark-storage
test-reference: all
	python3 tests/sql_reference.py

build/vdb-storage-scalar: tests/storage_scalar.vi src/storage/scalar.vi src/storage/row.vi src/command/common.vi src/records.vi src/constants.vi $(BUILD_INPUTS)
	$(BUILD_NATIVE) tests/storage_scalar.vi

build/vdb-storage-page: tests/storage_page.vi $(wildcard src/storage/*.vi) src/command/common.vi src/records.vi src/constants.vi $(BUILD_INPUTS)
	$(BUILD_NATIVE) tests/storage_page.vi

build/vdb-storage-heap: tests/storage_heap.vi $(wildcard src/storage/*.vi) src/command/common.vi src/records.vi src/constants.vi $(BUILD_INPUTS)
	$(BUILD_NATIVE) tests/storage_heap.vi

build/vdb-migrate-binary: $(SOURCES) $(BUILD_INPUTS)
	$(BUILD_NATIVE) src/migrate_binary.vi

build/vdb-storage-wal: tests/storage_wal.vi $(wildcard src/storage/*.vi) src/constants.vi $(BUILD_INPUTS)
	$(BUILD_NATIVE) tests/storage_wal.vi

build/vdb-storage-io: tests/storage_io.vi $(wildcard src/storage/*.vi) src/constants.vi $(BUILD_INPUTS)
	$(BUILD_NATIVE) tests/storage_io.vi

build/vdb-storage-checkpoint: tests/storage_checkpoint.vi $(wildcard src/storage/*.vi) src/constants.vi $(BUILD_INPUTS)
	$(BUILD_NATIVE) tests/storage_checkpoint.vi

build/vdb-storage-create: tests/storage_create.vi $(wildcard src/storage/*.vi) src/constants.vi $(BUILD_INPUTS)
	$(BUILD_NATIVE) tests/storage_create.vi

build/vdb-storage-database: tests/storage_database.vi $(wildcard src/storage/*.vi) src/constants.vi $(BUILD_INPUTS)
	$(BUILD_NATIVE) tests/storage_database.vi

build/vdb-storage-transaction: tests/storage_transaction.vi $(wildcard src/storage/*.vi) src/constants.vi $(BUILD_INPUTS)
	$(BUILD_NATIVE) tests/storage_transaction.vi

.PHONY: test-storage-io test-storage-io-raw
test-storage-io: build/vdb-storage-io
	@set -e; tmp=$$(mktemp -d); trap 'rm -rf "$$tmp"' EXIT; VDB_IO_TEST_DIR="$$tmp" ./build/vdb-storage-io
	python3 tests/storage_io_fault.py
	python3 tests/storage_io_lock.py

# Independent raw I/O and offline replay diagnostics.
test-storage-io-raw: build/vdb-storage-io
	@set -e; tmp=$$(mktemp -d); trap 'rm -rf "$$tmp"' EXIT; VDB_IO_TEST_DIR="$$tmp" VDB_IO_TEST_MODE=raw ./build/vdb-storage-io; VDB_IO_TEST_DIR="$$tmp" VDB_IO_TEST_MODE=replay ./build/vdb-storage-io
	python3 tests/storage_io_fault.py --raw-only

test-storage: test-storage-io build/vdb-storage-scalar build/vdb-storage-page build/vdb-storage-heap build/vdb-storage-wal build/vdb-storage-transaction build/vdb-storage-checkpoint build/vdb-storage-database build/vdb-storage-create
	./build/vdb-storage-wal
	@set -e; tmp=$$(mktemp -d); trap 'rm -rf "$$tmp"' EXIT; VDB_IO_TEST_DIR="$$tmp" ./build/vdb-storage-transaction
	@set -e; tmp=$$(mktemp -d); trap 'rm -rf "$$tmp"' EXIT; VDB_IO_TEST_DIR="$$tmp" ./build/vdb-storage-checkpoint
	python3 tests/storage_database_runner.py database create
	./build/vdb-storage-scalar
	@set -e; tmp=$$(mktemp -d); trap 'rm -rf "$$tmp"' EXIT; VDB_PAGE_TEST_FILE="$$tmp/page.vdb" ./build/vdb-storage-page
	@set -e; tmp=$$(mktemp -d); trap 'rm -rf "$$tmp"' EXIT; VDB_PAGE_TEST_FILE="$$tmp/heap.vdb" ./build/vdb-storage-heap

test-build:
	python3 tests/build_native.py

benchmark-storage: all
	python3 tests/benchmark_storage.py --rows 1000 --repeats 10 --output build/storage-baseline.json

.PHONY: benchmark-joins
build/vdb-benchmark-join: $(SOURCES) $(BUILD_INPUTS)
	$(BUILD_NATIVE) src/benchmark_join.vi

benchmark-joins: build/vdb-benchmark-join
	python3 tests/benchmark_joins.py "$<"

.PHONY: test-studio test-studio-state test-server test-server-offline
test-studio: all build/vdb-studio build/vdb-server
	python3 tests/studio_api.py

test-studio-state:
	node tests/studio_state.js

build/vdb-server-wire-bytes: tests/server_wire_bytes.vi driver/vdb_client.vi server/session.vi $(BUILD_INPUTS)
	$(BUILD_NATIVE) tests/server_wire_bytes.vi

test-server-offline: build/vdb-server-wire-bytes build/vdb-native-client-example build/vdbc-offline
	./build/vdb-server-wire-bytes
	./build/vdbc-offline
	python3 tests/server_protocol.py --offline

test-server: all build/vdb-server build/vdb-server-wire-bytes build/vdb-native-client-example build/vdb-native-params-test build/vdbc-offline build/vdbc-integration build/vdbc-application
	./build/vdb-server-wire-bytes
	./build/vdbc-offline
	python3 tests/server_protocol.py

clean:
	rm -f "$(BUILD)" build/vdb-studio build/vdb-server build/vdb-server-wire-bytes build/vdb-native-client-example build/vdb-native-params-test build/vdbc-offline build/vdbc-integration build/vdbc-application build/vdb-storage-scalar build/vdb-storage-page build/vdb-storage-heap build/vdb-storage-wal build/vdb-storage-io build/vdb-storage-transaction build/vdb-storage-checkpoint build/vdb-storage-database build/vdb-storage-create build/vdb-migrate-binary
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
