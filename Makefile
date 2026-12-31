# Blood 0.0.22 blocks the Linux UI host's inline assembly in external packages.
# Build the pinned packages as workspace members at their original pkg/ paths.
BLOOD_REV := 0d07ddcf89721ce27cff19f8a346029fc0f28937
BLOOD_SHA := ae8ab875f2de500625e6b6044fa964595e9bb3ab5b0b86fa485bccc4cb3d4e81
WGPU := v29.0.1.1
WGPU_SHA := 95a4d90c071005a98d03eab348beaa6b07e16eb00d1dcdb9f8348f75eb97ec5a
NATIVE := .blood/native
ARCHIVE := x-cast-linux-x86_64.tar.gz
CC_WRAPPER := $(NATIVE)/wgpu-$(WGPU)/clang
BASE := pkg/.xcast-$(BLOOD_REV)
SVG_PATCHES := patches/svg-radial.patch patches/svg-clip.patch patches/svg-hsl.patch patches/svg-blend.patch \
               patches/svg-dash.patch
SVG_SOURCES := $(wildcard extensions/svg/*.blood)
DATA_XML := /usr/share/wayland-protocols/staging/ext-data-control/ext-data-control-v1.xml
PACKAGES := $(BASE)-svg $(BASE)-modifiers $(BASE)-vulkan
ifneq ($(wildcard $(DATA_XML)),)
PACKAGES += $(NATIVE)/data-control.h
endif
LVP := $(NATIVE)/lvp.json
ICD := $(firstword $(wildcard /usr/share/vulkan/icd.d/lvp*.json) $(LVP))

.PHONY: build bundle dist deps check lint test integration
.NOTPARALLEL:
.DELETE_ON_ERROR:

build: deps
	BLOOD_CC="$(abspath $(CC_WRAPPER))" blood build xcast.main -o $(NATIVE)/xcast-host
	BLOOD_CC="$(abspath $(CC_WRAPPER))" blood build xcast.client.main -o $(NATIVE)/xcast
	mv -f $(NATIVE)/xcast-host xcast-host
	mv -f $(NATIVE)/xcast xcast

# Keep installed launchers independent of the temporary build directory.
bundle: deps
	rm -rf $(NATIVE)/bundle
	mkdir -p $(NATIVE)/bundle/lib $(NATIVE)/bundle/sdk
	XCAST_WGPU_RPATH='$$ORIGIN/lib' BLOOD_CC="$(abspath $(CC_WRAPPER))" blood build xcast.main -o $(NATIVE)/bundle/xcast-host
	XCAST_WGPU_RPATH='$$ORIGIN/lib' BLOOD_CC="$(abspath $(CC_WRAPPER))" blood build xcast.client.main -o $(NATIVE)/bundle/xcast
	cp $(NATIVE)/wgpu-$(WGPU)/lib/libwgpu_native.so $(NATIVE)/bundle/lib/
	cp -R assets $(NATIVE)/bundle/
	cp -R sdk/lib $(NATIVE)/bundle/sdk/

# Ship just the runtime, plugin SDK and notices. Test a fresh extraction
# outside the workspace so the build tree cannot mask missing files.
dist: bundle
	mkdir -p $(NATIVE)/bundle/licenses/blood
	bsdtar -xzf $(NATIVE)/blood.tar.gz -C $(NATIVE)/bundle/licenses/blood --strip-components 1 \
	    $(addprefix blood-$(BLOOD_REV)/,LICENSE THIRD-PARTY-NOTICES.md UNICODE-LICENSE.txt)
	curl -fsSL --retry 3 https://raw.githubusercontent.com/gfx-rs/wgpu-native/$(WGPU)/LICENSE.MIT -o $(NATIVE)/bundle/licenses/wgpu-native.MIT
	echo "c7fea58d1cfe49634cd92e54fc10a9d871f4b275321a4cd8c09e449122caaeb4  $(NATIVE)/bundle/licenses/wgpu-native.MIT" | sha256sum -c -
	cd $(NATIVE) && bsdtar -czf $(ARCHIVE) -C bundle xcast xcast-host assets lib sdk licenses
	@set -eu; stage=$$(mktemp -d); trap 'rm -rf "$$stage"' EXIT; \
	    bsdtar -xzf $(NATIVE)/$(ARCHIVE) -C "$$stage"; \
	    "$$stage/xcast" --help >/dev/null; \
	    "$$stage/xcast-host" --help >/dev/null
	cd $(NATIVE) && sha256sum $(ARCHIVE) > $(ARCHIVE).sha256

deps: $(PACKAGES) $(CC_WRAPPER)

check lint: $(PACKAGES)
	blood $@ src

test: deps
	BLOOD_CC="$(abspath $(CC_WRAPPER))" blood test src
	blood test pkg/svg

integration: build $(ICD)
	cd integration && VK_DRIVER_FILES="$(abspath $(ICD))" blood run

# Older distros can build the launcher without passive Wayland history.
$(NATIVE)/data-control.h: $(DATA_XML)
	mkdir -p $(NATIVE)
	wayland-scanner private-code $< $(NATIVE)/data-control.c
	wayland-scanner client-header $< $@

$(NATIVE)/blood.tar.gz:
	mkdir -p $(NATIVE)
	curl -fsSL --retry 3 https://codeload.github.com/anomalyco/blood/tar.gz/$(BLOOD_REV) -o $@

$(BASE): | $(NATIVE)/blood.tar.gz
	@test ! -e pkg || { echo "Move the existing pkg directory aside before fetching Blood $(BLOOD_REV)." >&2; exit 1; }
	echo "$(BLOOD_SHA)  $(NATIVE)/blood.tar.gz" | sha256sum -c -
	bsdtar -xzf $(NATIVE)/blood.tar.gz -C $(NATIVE) --strip-components 1 $(addprefix blood-$(BLOOD_REV)/pkg/,abi ui verify yaml)
	mv $(NATIVE)/pkg pkg
	touch $@

# Upgrade existing UI workspaces without replacing their package tree.
$(BASE)-images: $(BASE) | $(NATIVE)/blood.tar.gz
	echo "$(BLOOD_SHA)  $(NATIVE)/blood.tar.gz" | sha256sum -c -
	bsdtar -xzf $(NATIVE)/blood.tar.gz --strip-components 1 $(addprefix blood-$(BLOOD_REV)/pkg/,image color xml)
	touch $@

# The pinned X11 host reports chords but omits standalone modifier changes.
$(BASE)-modifiers: $(BASE) patches/ui-x11-modifiers.patch | $(NATIVE)/blood.tar.gz
	echo "$(BLOOD_SHA)  $(NATIVE)/blood.tar.gz" | sha256sum -c -
	@set -eu; stage=$$(mktemp -d $(NATIVE)/ui.XXXXXX); trap 'rm -rf "$$stage"' EXIT; \
	    bsdtar -xzf $(NATIVE)/blood.tar.gz -C "$$stage" --strip-components 1 blood-$(BLOOD_REV)/pkg/ui/linux/x11_linux.c; \
	    patch --batch --fuzz=0 -s -p1 -d "$$stage" < patches/ui-x11-modifiers.patch; \
	    mv "$$stage/pkg/ui/linux/x11_linux.c" pkg/ui/linux/x11_linux.c
	touch $@

# Match instance creation to the Linux renderer's explicit Vulkan adapter.
$(BASE)-vulkan: $(BASE) patches/ui-vulkan-instance.patch | $(NATIVE)/blood.tar.gz
	@set -eu; stage=$$(mktemp -d $(NATIVE)/gpu.XXXXXX); trap 'rm -rf "$$stage"' EXIT; \
	    bsdtar -xzf $(NATIVE)/blood.tar.gz -C "$$stage" --strip-components 1 blood-$(BLOOD_REV)/pkg/ui/linux/wgpu_linux.c; \
	    patch --batch --fuzz=0 -s -p1 -d "$$stage" < patches/ui-vulkan-instance.patch; \
	    mv "$$stage/pkg/ui/linux/wgpu_linux.c" pkg/ui/linux/wgpu_linux.c
	touch $@

# Always apply local extensions to a pristine SVG tree. Leave the last
# working package intact if a download, checksum or patch fails.
$(BASE)-svg: $(BASE)-images $(SVG_PATCHES) $(SVG_SOURCES) Makefile | $(NATIVE)/blood.tar.gz
	echo "$(BLOOD_SHA)  $(NATIVE)/blood.tar.gz" | sha256sum -c -
	@set -eu; stage=$$(mktemp -d $(NATIVE)/svg.XXXXXX); trap 'rm -rf "$$stage"' EXIT; \
	    bsdtar -xzf $(NATIVE)/blood.tar.gz -C "$$stage" --strip-components 1 blood-$(BLOOD_REV)/pkg/svg; \
	    for file in $(SVG_PATCHES); do patch --batch --fuzz=0 -s -p1 -d "$$stage" < "$$file"; done; \
	    cp $(SVG_SOURCES) "$$stage/pkg/svg/"; \
	    if test -d pkg/svg; then mv pkg/svg "$$stage/old"; fi; \
	    mv "$$stage/pkg/svg" pkg/svg
	touch $@

# Keep the headers and shared library local to this checkout.
$(CC_WRAPPER): Makefile
	@test "$$(uname -sm)" = "Linux x86_64" || { echo "The bundled wgpu-native build requires Linux x86_64." >&2; exit 1; }
	mkdir -p $(@D)
	test -f $(@D)/wgpu.zip || curl -fsSL --retry 3 https://github.com/gfx-rs/wgpu-native/releases/download/$(WGPU)/wgpu-linux-x86_64-release.zip -o $(@D)/wgpu.zip
	echo "$(WGPU_SHA)  $(@D)/wgpu.zip" | sha256sum -c -
	bsdtar -xf $(@D)/wgpu.zip -C $(@D) include lib/libwgpu_native.so
	printf '%s\n' '#!/bin/sh' 'prefix="$$(dirname "$$0")"' \
	    'exec clang -DUI_LINUX_HAS_WGPU=1 -I"$$prefix/include" -L"$$prefix/lib" -Wl,--as-needed,-rpath,"$${XCAST_WGPU_RPATH:-$$prefix/lib}" "$$@"' > $@
	chmod +x $@

# Xvfb needs a software Vulkan driver. On Arch, unpack the package matched
# to the local sync database without installing anything on the desktop.
$(LVP):
	mkdir -p $(NATIVE)/mesa
	@set -eu; set -- $$(pacman -Sp --print-format '%n %l %h' vulkan-swrast | awk '$$1 == "vulkan-swrast" {print $$2, $$3}'); \
	    test "$$#" = 2 || { echo "Install Mesa's software Vulkan driver or pass ICD=/path/to/lvp.json." >&2; exit 1; }; \
	    curl -fsSL --retry 3 "$$1" -o $(NATIVE)/mesa.pkg; \
	    echo "$$2  $(NATIVE)/mesa.pkg" | sha256sum -c -
	bsdtar -xf $(NATIVE)/mesa.pkg -C $(NATIVE)/mesa usr/lib/libvulkan_lvp.so usr/share/vulkan/icd.d
	sed 's|"libvulkan_lvp.so"|"$(abspath $(NATIVE))/mesa/usr/lib/libvulkan_lvp.so"|' $(NATIVE)/mesa/usr/share/vulkan/icd.d/lvp*.json > $@
