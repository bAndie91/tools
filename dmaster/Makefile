
INSTALL_WRAPPER =
MANFILE_COMPRESSOR = xz
MANFILE_EXT = xz
MANPREFIX = /usr/share/man

MAN_VOL5_SOURCES = daemontab
MAN_VOL8_SOURCES = dmaster dmaster-signal dmaster-reload

MAN_VOL5_TARGETS = $(foreach name,$(MAN_VOL5_SOURCES),$(MANPREFIX)/man5/$(name).5.$(MANFILE_EXT))
MAN_VOL8_TARGETS = $(foreach name,$(MAN_VOL8_SOURCES),$(MANPREFIX)/man8/$(name).8.$(MANFILE_EXT))


default:
	$(error hint: make install)
.PHONY: default


.PHONY: install
install: \
 /sbin/dmaster /sbin/dmaster-signal /sbin/dmaster-dump /sbin/dmaster-status /sbin/dmaster-reload \
 $(MAN_VOL5_TARGETS) $(MAN_VOL8_TARGETS)
	$(warning Don't forget to install /sbin/dmaster as a respawn process, eg. put in /etc/inittab, see "man 8 dmaster" for examples.)

/sbin/dmaster /sbin/dmaster-signal /sbin/dmaster-dump /sbin/dmaster-status /sbin/dmaster-reload: /sbin/%: %
	$(INSTALL_WRAPPER) install $< $@

define install_manpage
	pod2man --name="$(3)" --section $(2) --utf8 "$(1)" | $(MANFILE_COMPRESSOR) | $(INSTALL_WRAPPER) tee "$(4).tmp" >/dev/null &&\
	$(INSTALL_WRAPPER) mv -f "$(4).tmp" "$(4)"
endef

$(MAN_VOL8_TARGETS): $(MANPREFIX)/man8/%.8.$(MANFILE_EXT): %
	$(call install_manpage,$<,8,$<,$@)

$(MANPREFIX)/man5/daemontab.5.$(MANFILE_EXT): dmaster
	$(call install_manpage,$<,5,daemontab,$@)


README.md: dmaster dmaster-signal
	cat $^ | pod2markdown --utf8 | sed -e 's/^# /#&/; s/^## NAME/# NAME/' > "$@~" && mv "$@~" "$@"


.PHONY: try-install-dependencies
try-install-dependencies:
	$(INSTALL_WRAPPER) apt install libtime-duration-perl netcat-openbsd psmisc



define remove
[ ! -e $(1) ] || $(INSTALL_WRAPPER) rm -v $(1)
endef

.PHONY: uninstall-dmaster
uninstall-dmaster:
	@$(call remove,/sbin/dmaster)
	@$(call remove,/sbin/dmaster-signal)
	@$(call remove,/sbin/dmaster-dump)
	@$(call remove,/sbin/dmaster-status)
	@$(foreach path,$(MAN_VOL5_TARGETS),$(call remove,$(path));)
	@$(foreach path,$(MAN_VOL8_TARGETS),$(call remove,$(path));)
