# Bebu 0.1 preview

Bebu captions audio playing through the default computer output. Choose a spoken language or Auto-detect, then choose English translation or original-language subtitles. Use Pause to stop caption processing and close the window to stop capture. Restart after changing playback devices.

## Downloads

[Windows x64 setup](https://github.com/NachoAverageCoder/Bebu/releases/download/v0.1.0-preview.1/Bebu-0.1-Windows-x64-Setup.exe) · [Linux Mint 22 package](https://github.com/NachoAverageCoder/Bebu/releases/download/v0.1.0-preview.1/Bebu-0.1-Mint22-amd64.deb) · [SHA-256 checksums](https://github.com/NachoAverageCoder/Bebu/releases/download/v0.1.0-preview.1/SHA256SUMS)

## Choose one installer

* **Windows 10/11 x64** — Run Bebu-0.1-Windows-x64-Setup.exe. The unsigned preview installs for your account and creates Start menu and desktop shortcuts. Setup needs Internet for Python and dependencies. If the native library import check fails, check the Microsoft Visual C++ x64 runtime. Remove via Installed apps. Windows installation and WASAPI capture still require native testing.
* **Linux Mint 22.x x86-64** — Open Bebu-0.1-Mint22-amd64.deb with Package Installer, or run `sudo apt install ./Bebu-0.1-Mint22-amd64.deb`. Start Bebu Preview from the menu. The first launch sets up a private Python environment under ~/.local/share/bebu-preview. Use `sudo apt remove bebu-preview` to remove the package. User data remains.

Both previews need Internet on first launch to download the multilingual Whisper Small model (about 465 MB). Later runs use the local Hugging Face cache. The cache may be shared with other applications and remains after uninstall. Audio is processed on the CPU. Captions are approximate. Pause discards new audio while the stream remains open. Neither preview writes recordings or transcripts. Windows uses WASAPI loopback. Mint uses parec.

The existing Mint GPU edition is separate. Its GTK, panel, NLLB and Mimvox integration sources are preserved under linux/ for development. They require separately provisioned local models and runtimes. The preview installers exclude those features, voice data, model weights and private settings.

## Build from Linux

Use ./build.sh linux with dpkg-deb. For Windows, install NSIS 3 and run the following from this folder.

```sh
mkdir -p /tmp/bebu-tools
curl -fL https://files.pythonhosted.org/packages/3d/51/e682e060813424467f14ae964dd7022f8fc537fea5803b5aab0ba1eca9cc/uv-0.11.21-py3-none-win_amd64.whl -o /tmp/bebu-tools/uv.zip
echo 'd956ba9470d5267cc0ea3d7572cac3bf045bc78adad5b031b5558c6df13d2e19  /tmp/bebu-tools/uv.zip' | sha256sum -c - && unzip -jo /tmp/bebu-tools/uv.zip '*/uv.exe' '*LICENSE*' -d /tmp/bebu-tools
TOOLS=/tmp/bebu-tools ./build.sh windows
```

Each build uses its own playback.py and hashed requirements file. The common UI is bebu.py. Run verify.py with a staged application directory and a short Tagalog test clip in the preview environment with the model cached.

## Release status

Bebu's original source code is available under the [MIT license](LICENSE). Third-party dependencies retain their own licenses. The Windows installer includes uv and its license files. Model terms are separate. See the [Whisper repository](https://github.com/openai/whisper), [faster-whisper](https://github.com/SYSTRAN/faster-whisper) and [NLLB model card](https://huggingface.co/facebook/nllb-200-distilled-600M). Do not bundle personal profiles or third-party model files in source releases.
