##
# Raw files for opd2511Pkg.
#
# EMPTY ON PURPOSE.
#
# Every other platform's RAW.inc ships vendor blobs out of the Binaries submodule:
# pagani's pulls 90 files from Binaries/pagani/RawFiles/ (SecParti.cfg, panel XML
# per panel variant, and similar). Device-Binaries has no OPPO set, so there is
# nothing to reference here, and copying pagani's lines would produce a firmware
# that either fails to build (missing files) or claims a panel it does not have.
#
# Known gaps this leaves, all TODO(board) — none of them can be closed from this
# repository:
#
#   * SecParti.cfg: pagani ships one. Whether QcomPkg's SEC requires it on SM8850P,
#     and what its contents are on this unit, is unmeasured.
#   * Panel XML / DCC: this board's panel tuning lives in /odm/etc/PanelChaplin/
#     (67 files) and /odm/etc/display/ (one qdcm json) on the device - see
#     docs/panel.md in the device repository. It is not in the Binaries tree and
#     must not be committed (vendor firmware, see proprietary-files.txt).
#   * USE_CUSTOM_DISPLAY_DRIVER is 0 in opd2511.dsc, so the conditional blocks the
#     other platforms carry would not be compiled even if the files existed.
#
# SPDX-License-Identifier: BSD-2-Clause-Patent
##
