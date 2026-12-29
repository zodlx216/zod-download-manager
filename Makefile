.PHONY: build test run run-headless clean package package-linux package-windows

build:
	@bash scripts/build.sh

test: build

run:
	@bash scripts/zdm-cli.sh start

run-headless:
	@bash scripts/zdm-cli.sh start --no-window

package-linux:
	@bash scripts/build-linux-packages.sh

package-windows:
	@bash scripts/build-windows-cross.sh

clean:
	rm -rf bin dist core-rust/target backend-python/__pycache__

package: build
	zip -qr zdm-polyglot.zip assets backend-python bin core-rust desktop-kotlin extension-js frontend-web installer native-c native-messaging plugins scripts Makefile README.md
