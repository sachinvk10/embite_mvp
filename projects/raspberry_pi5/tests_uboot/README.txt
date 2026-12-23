U-Boot / bootloader stage tests (serial console required)
==========================================================

Run only when:
  - dut.boot_connection.type: serial is configured in project.yaml
  - EmbITE StageManager / transport pre-check passes (not SSH-only)

Place .tst files here using future UBOOT_* DSL (mmc list, pci enum, etc.).

Example (not active until uboot actions are registered):

  # tests_uboot/storage_smoke.tst

Do not put Linux SSH DSL (GET_*, NET_*, HDMI_*) in this folder.