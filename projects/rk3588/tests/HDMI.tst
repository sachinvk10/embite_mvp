# Generic HDMI validation (no display required for detect/status)
HDMI_LIST
HDMI_DETECT
HDMI_SELECT 1

HDMI_STATUS
HDMI_EDID
HDMI_MODES
HDMI_CURRENT_MODE
HDMI_AUDIO

# With a display connected on PORT 1, uncomment:
# HDMI_SET_MODE 1920x1080 60
# HDMI_CURRENT_MODE

# For HDMI input ports (if detected), use HDMI_SIGNAL instead of EDID/MODES:
# HDMI_SELECT 2
# HDMI_SIGNAL