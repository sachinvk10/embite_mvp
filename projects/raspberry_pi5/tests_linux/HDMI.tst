# Generic HDMI validation (no display required for detect/status)
HDMI_LIST
HDMI_DETECT
HDMI_SELECT 1

HDMI_STATUS
HDMI_EDID
HDMI_MODES
HDMI_CURRENT_MODE
HDMI_AUDIO

# Display on micro-HDMI 1 (PORT1 / HDMI-A-1). For port 2, use HDMI_SELECT 2.
# With a display connected, optionally uncomment:
# HDMI_SET_MODE 1920x1080 60
# HDMI_CURRENT_MODE