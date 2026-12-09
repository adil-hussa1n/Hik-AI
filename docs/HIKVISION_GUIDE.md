# Hikvision & Universal RTSP/ONVIF Camera Guide

Hik-AI operates strictly as a **read-only RTSP consumer** and works with **any ONVIF or RTSP-compatible camera, DVR, or NVR** (Hikvision, Dahua, Reolink, TP-Link Tapo, Ezviz, Imou, Uniview, etc.). Your existing DVR/NVR continues recording to its internal hard drive independently.

## 1. Finding Your Hikvision DVR/NVR IP Address

1. **Via HIK-AI Discovery**: Open **Cameras -> Discover Devices**, select your Wi-Fi subnet (e.g. `192.168.0.0/24`), and click **Scan Network**. HIK-AI uses ONVIF WS-Discovery and safe local port probes (`554`, `8000`, `80`).
2. **Via Router Admin (TP-Link Archer C6 V4 / Cudy WR1200 V2)**: Check DHCP Client List for a host named `Hikvision` or `DS-...` and reserve a static DHCP IP so its address never changes after a power outage.
3. **Via Hikvision SADP Tool**: Official Hikvision SADP utility on Windows lists all Hikvision devices on the LAN with IP, port, and model.

## 2. Enabling RTSP & Creating a Least-Privilege Read-Only User (Recommended)

1. Log into your Hikvision DVR/NVR web interface (`http://<DVR_IP>`).
2. Go to **Configuration -> Network -> Advanced Settings -> Integration Protocol / Platform Access**:
   - Ensure **RTSP** is enabled (default port `554`).
   - Optionally enable **ONVIF** if using WS-Discovery.
3. Go to **Configuration -> System -> User Management**:
   - Create a dedicated user (e.g. `hik_ai_view`) with **Operator** or **Remote Live View** permissions only - do not grant system configuration or storage formatting rights.

## 3. Hikvision RTSP Channel Mapping

Standard Hikvision URL format:
```text
rtsp://USERNAME:PASSWORD@IP_ADDRESS:554/Streaming/Channels/<CHANNEL_CODE>
```
- **Camera 1**: Main = `101`, Substream = `102`
- **Camera 2**: Main = `201`, Substream = `202`
- **Camera 3**: Main = `301`, Substream = `302`
- **Camera N**: Main = `N01`, Substream = `N02`

HIK-AI automatically URL-encodes special characters (like `@`, `#`, `:`, `/`) in passwords and uses **RTSP over TCP** by default for frame reliability over Wi-Fi/LAN.

## 4. Verifying with VLC Media Player (Independent Check)

1. Open VLC -> **Media -> Open Network Stream**.
2. Paste `rtsp://USERNAME:PASSWORD@192.168.0.X:554/Streaming/Channels/102`.
3. Under **Show more options**, verify caching is ~300ms and stream plays cleanly.

## 5. Testing via HIK-AI CLI (Password Never Echoed)

```powershell
.\scripts\test-camera.ps1 -IpAddress 192.168.0.100 -Username hik_ai_view -Channel 1 -StreamType sub
```

## 6. Common Troubleshooting

- **AUTH_FAILED (401)**: Wrong username/password, or Hikvision RTSP Digest/Basic mismatch. Check DVR time sync & user permissions.
- **INVALID_CHANNEL (404/454)**: Channel number inactive on DVR/NVR, or substream disabled in **Video/Audio** settings on the DVR.
- **RTSP_PORT_CLOSED**: Port `554` disabled or customized on DVR.
- **UNSUPPORTED_CODEC / H.265+**: In Hikvision DVR **Video/Audio -> Substream**, set Video Encoding to **H.264** (and turn off H.265+) for lowest CPU decode cost and best reliability on Windows Intel iGPU.
