# 🛠️ Installation Guide

This guide will help you set up the Video Translator & Voice Generator on your system.

## 📋 Prerequisites

### System Requirements
- **Operating System**: Windows 10+, macOS 10.15+, or Linux (Ubuntu 18.04+)
- **Python**: Version 3.8 or higher
- **RAM**: 4GB minimum (8GB recommended for better performance)
- **Storage**: 2GB free space for processing
- **Internet**: Required for translation services and TTS

### Required Software

#### 1. Python Installation

**Windows:**
1. Download Python from [python.org](https://www.python.org/downloads/)
2. Run the installer and check "Add Python to PATH"
3. Verify installation: `python --version`

**macOS:**
```bash
# Using Homebrew
brew install python

# Or download from python.org
```

**Linux (Ubuntu/Debian):**
```bash
sudo apt update
sudo apt install python3 python3-pip
```

#### 2. FFmpeg Installation

**Windows:**
1. Download FFmpeg from [ffmpeg.org](https://ffmpeg.org/download.html)
2. Extract to `C:\ffmpeg`
3. Add `C:\ffmpeg\bin` to your system PATH
4. Verify: `ffmpeg -version`

**macOS:**
```bash
# Using Homebrew
brew install ffmpeg

# Verify installation
ffmpeg -version
```

**Linux (Ubuntu/Debian):**
```bash
sudo apt update
sudo apt install ffmpeg

# Verify installation
ffmpeg -version
```

## 🚀 Installation Steps

### 1. Clone the Repository

```bash
git clone https://github.com/mbola-raoelina/video_transcript.git
cd video_transcript
```

### 2. Create Virtual Environment (Recommended)

**Windows:**
```bash
python -m venv video_translator_env
video_translator_env\Scripts\activate
```

**macOS/Linux:**
```bash
python3 -m venv video_translator_env
source video_translator_env/bin/activate
```

### 3. Install Dependencies

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

### 4. Verify Installation

Test the installation with a simple command:

```bash
python -c "import streamlit, whisper, edge_tts; print('✅ All dependencies installed successfully!')"
```

## 🎯 Quick Start

### Launch the Application

**For French Translation:**
```bash
streamlit run English_To_French.py
```

**For Spanish Translation:**
```bash
streamlit run English_To_Spanish.py
```

### Access the Web Interface

1. Open your browser
2. Navigate to `http://localhost:8501`
3. Upload a video file
4. Configure settings and start translation

## 🔧 Configuration

### Environment Variables (Optional)

Create a `.env` file in the project directory:

```env
# Translation API Keys (if using premium services)
GOOGLE_TRANSLATE_API_KEY=your_api_key_here

# FFmpeg Path (if not in system PATH)
FFMPEG_PATH=/path/to/ffmpeg

# Logging Level
LOG_LEVEL=INFO
```

### Custom Voice Configuration

You can modify voice options in the respective Python files:

**French Voices (`English_To_French.py`):**
```python
VOICE_CHOICES = [
    "fr-CA-SylvieNeural", 
    "fr-FR-DeniseNeural", 
    "fr-CA-CHantalNeural",
    "fr-FR-HenriNeural",
    "fr-FR-CelesteNeural"
]
```

**Spanish Voices (`English_To_Spanish.py`):**
```python
VOICE_CHOICES = [
    "es-MX-DaliaNeural",
    "es-ES-ElviraNeural", 
    "es-MX-JorgeNeural",
    # ... more voices
]
```

## 🐛 Troubleshooting

### Common Issues

#### 1. FFmpeg Not Found
```
Error: ffmpeg not found. Please install ffmpeg first.
```

**Solution:**
- Ensure FFmpeg is installed and in your system PATH
- On Windows, restart your command prompt after adding to PATH

#### 2. Python Import Errors
```
ModuleNotFoundError: No module named 'streamlit'
```

**Solution:**
```bash
pip install -r requirements.txt
```

#### 3. Permission Errors (Windows)
```
PermissionError: [WinError 5] Access is denied
```

**Solution:**
- Run Command Prompt as Administrator
- Or use a different directory with write permissions

#### 4. Audio/Video Codec Issues
```
Error: Could not find encoder 'libx264'
```

**Solution:**
- Ensure FFmpeg is compiled with required codecs
- Try installing FFmpeg with full codec support

#### 5. Memory Issues
```
RuntimeError: CUDA out of memory
```

**Solution:**
- Use smaller Whisper models: `whisper.load_model("tiny")` or `whisper.load_model("base")`
- Process shorter video segments
- Close other applications to free up RAM

### Performance Optimization

#### 1. Use Smaller Whisper Models
Edit the model size in both Python files:
```python
model = whisper.load_model("base")  # Instead of "large"
```

Available models (smaller to larger):
- `tiny` - Fastest, least accurate
- `base` - Good balance (recommended)
- `small` - Better accuracy
- `medium` - High accuracy
- `large` - Best accuracy, slowest

#### 2. Reduce Video Quality for Processing
For faster processing, you can reduce video resolution:
```python
# Add to video processing functions
video = video.resize(height=480)  # Reduce to 480p
```

#### 3. Batch Processing
For multiple videos, use the demo script:
```bash
python demo.py --input video1.mp4 --language french
python demo.py --input video2.mp4 --language spanish
```

## 📞 Support

If you encounter issues not covered in this guide:

1. **Check the Issues**: [GitHub Issues](https://github.com/mbola-raoelina/video_transcript/issues)
2. **Create a New Issue**: Provide detailed error messages and system information
3. **Community Support**: [GitHub Discussions](https://github.com/mbola-raoelina/video_transcript/discussions)

## 🔄 Updates

To update the application:

```bash
git pull origin main
pip install -r requirements.txt --upgrade
```

## 🗑️ Uninstallation

To completely remove the application:

```bash
# Deactivate virtual environment
deactivate

# Remove the directory
rm -rf video_transcript  # Linux/macOS
# or
rmdir /s video_transcript  # Windows

# Remove FFmpeg (if installed separately)
# Follow the reverse of your installation method
```

---

**Need Help?** Check our [FAQ](FAQ.md) or [Contact Support](mailto:support@example.com)
