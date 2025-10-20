# 🎬 Video Translator & Voice Generator

[![Python](https://img.shields.io/badge/Python-3.8%2B-blue.svg)](https://python.org)
[![Streamlit](https://img.shields.io/badge/Streamlit-Web%20App-red.svg)](https://streamlit.io)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

> **Transform your videos into multiple languages with perfect synchronization!**

This application translates video audio from English to French and Spanish using advanced AI technology, neural text-to-speech, and precise audio synchronization. Perfect for content creators, educators, and businesses looking to reach global audiences.

## 🌟 Features

### 🎯 **Core Capabilities**
- **🔄 Automatic Transcription**: Uses OpenAI Whisper for accurate speech recognition
- **🌍 Smart Translation**: Google Translator integration for natural language conversion
- **🗣️ Neural TTS**: High-quality voices with Edge TTS technology
- **⚡ Perfect Sync**: Maintains original video timing with translated audio
- **📊 Debug Logging**: Comprehensive logs for troubleshooting and review
- **🖥️ Web Interface**: User-friendly Streamlit application

### 🎨 **User Experience**
- **📱 Intuitive UI**: Simple drag-and-drop interface
- **🎚️ Voice Customization**: Multiple voice options and speed control
- **📥 Easy Download**: Direct download of translated videos
- **🔧 Error Handling**: Robust error handling with fallback options
- **📈 Progress Tracking**: Real-time progress indicators

## 🚀 Quick Start

### Prerequisites

- **Python**: 3.8 or higher
- **FFmpeg**: Must be installed and accessible in system PATH
  - [Download FFmpeg](https://ffmpeg.org/download.html)
  - [Installation Guide](https://www.ffmpeg.org/download.html#build-windows)

### Installation

1. **Clone the repository**
   ```bash
   git clone https://github.com/mbola-raoelina/video_transcript.git
   cd video_transcript
   ```

2. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

3. **Run the application**
   
   **For French Translation:**
   ```bash
   streamlit run English_To_French.py
   ```
   
   **For Spanish Translation:**
   ```bash
   streamlit run English_To_Spanish.py
   ```

## 📁 Project Structure

```
video_transcript/
├── 📄 English_To_French.py      # French translation application
├── 📄 English_To_Spanish.py     # Spanish translation application  
├── 📄 requirements.txt          # Python dependencies
├── 📄 README.md                # This file
└── 📁 assets/                   # Documentation and examples
```

## 🎯 Supported Languages & Voices

### 🇫🇷 French Translation
- **fr-CA-SylvieNeural**: Canadian French (Female)
- **fr-FR-DeniseNeural**: France French (Female)
- **fr-CA-CHantalNeural**: Canadian French (Female)
- **fr-FR-HenriNeural**: France French (Male)
- **fr-FR-CelesteNeural**: France French (Female)

### 🇪🇸 Spanish Translation
- **es-MX-DaliaNeural**: Mexican Spanish (Female)
- **es-ES-ElviraNeural**: Spain Spanish (Female)
- **es-MX-JorgeNeural**: Mexican Spanish (Male)
- **es-ES-AlvaroNeural**: Spain Spanish (Male)
- **es-AR-ElenaNeural**: Argentina Spanish (Female)
- **es-CO-SalomeNeural**: Colombia Spanish (Female)
- **es-PE-CamilaNeural**: Peru Spanish (Female)
- **es-US-PalomaNeural**: US Spanish (Female)

## 🔧 How It Works

### 1. **Transcript Generation**
- Uses Whisper AI to convert speech to text automatically
- Handles various accents and speaking styles
- Generates timestamped transcripts for precise synchronization

### 2. **Translation Process**
- Google Translator integration for accurate language conversion
- Intelligent text chunking for optimal translation quality
- Fallback mechanisms for translation failures

### 3. **Voice Generation**
- Edge TTS neural voices for natural-sounding speech
- Adjustable speaking rates and voice customization
- Multiple regional accents and dialects

### 4. **Audio Synchronization**
- Precise timing alignment with original video
- Dynamic duration adjustment for perfect sync
- Advanced gap detection and correction

### 5. **Video Merging**
- Seamless integration of translated audio with original video
- Maintains video quality and format
- Automatic file validation and error handling

## 📋 Usage Instructions

### Step-by-Step Guide

1. **Launch Application**
   - Choose your target language (French or Spanish)
   - Open the Streamlit interface in your browser

2. **Upload Video**
   - Select an MP4 video file with English audio
   - Preview the video (for files under 10 minutes)

3. **Configure Settings**
   - Choose your preferred voice from available options
   - Adjust speaking rate if needed (default: -10%)

4. **Start Translation**
   - Click the translate button
   - Monitor progress through the interface

5. **Download Results**
   - Get your translated video with perfect synchronization
   - Download debug logs for review

## 🛠️ Technical Requirements

### Dependencies
```
streamlit>=1.28.0
pydub>=0.25.1
moviepy>=1.0.3
deep-translator>=1.11.4
edge-tts>=6.1.9
openai-whisper>=20231117
nest-asyncio>=1.5.8
ffmpeg-python>=0.2.0
```

### System Requirements
- **OS**: Windows, macOS, or Linux
- **RAM**: 4GB minimum (8GB recommended)
- **Storage**: 2GB free space for processing
- **Network**: Internet connection for translation services

## 🎨 Advanced Features

### 🔍 **Debug & Monitoring**
- Comprehensive translation logs
- Audio synchronization reports
- Error tracking and resolution
- Performance metrics

### ⚙️ **Customization Options**
- Voice speed adjustment
- Regional accent selection
- Translation quality settings
- Output format options

### 🛡️ **Error Handling**
- Automatic retry mechanisms
- Fallback translation options
- File validation checks
- Graceful error recovery

## 🤝 Contributing

We welcome contributions! Please see our [Contributing Guidelines](CONTRIBUTING.md) for details.

### Development Setup
1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests if applicable
5. Submit a pull request

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 🙏 Acknowledgments

- **OpenAI Whisper** for speech recognition
- **Google Translator** for language translation
- **Microsoft Edge TTS** for neural voice synthesis
- **Streamlit** for the web interface
- **FFmpeg** for video processing

## 📞 Support

- **Issues**: [GitHub Issues](https://github.com/mbola-raoelina/video_transcript/issues)
- **Discussions**: [GitHub Discussions](https://github.com/mbola-raoelina/video_transcript/discussions)
- **Email**: [Contact Information](mailto:support@example.com)

## 🔮 Roadmap

### Upcoming Features
- [ ] **Additional Languages**: German, Italian, Portuguese
- [ ] **Batch Processing**: Multiple video translation
- [ ] **API Integration**: REST API for developers
- [ ] **Cloud Deployment**: Docker and cloud support
- [ ] **Advanced Audio**: Custom voice training
- [ ] **Subtitle Generation**: Automatic subtitle creation

---

<div align="center">

**Made with ❤️ for global content creators**

[⭐ Star this repo](https://github.com/mbola-raoelina/video_transcript) | [🐛 Report Bug](https://github.com/mbola-raoelina/video_transcript/issues) | [💡 Request Feature](https://github.com/mbola-raoelina/video_transcript/issues)

</div>