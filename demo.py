#!/usr/bin/env python3
"""
Video Translator Demo Script
============================

This script demonstrates the basic functionality of the Video Translator
without the Streamlit interface. Useful for testing and automation.

Usage:
    python demo.py --input video.mp4 --language french --voice fr-FR-DeniseNeural
    python demo.py --input video.mp4 --language spanish --voice es-MX-DaliaNeural
"""

import argparse
import os
import sys
from pathlib import Path

def main():
    parser = argparse.ArgumentParser(
        description="Video Translator Demo - Convert English videos to French or Spanish"
    )
    
    parser.add_argument(
        "--input", "-i",
        required=True,
        help="Input video file path (MP4 format)"
    )
    
    parser.add_argument(
        "--language", "-l",
        choices=["french", "spanish"],
        required=True,
        help="Target language for translation"
    )
    
    parser.add_argument(
        "--voice", "-v",
        help="Specific voice to use (optional)"
    )
    
    parser.add_argument(
        "--output", "-o",
        help="Output video file path (optional)"
    )
    
    parser.add_argument(
        "--rate", "-r",
        default="-10%",
        help="Speaking rate (default: -10%)"
    )
    
    args = parser.parse_args()
    
    # Validate input file
    if not os.path.exists(args.input):
        print(f"❌ Error: Input file '{args.input}' not found")
        sys.exit(1)
    
    if not args.input.lower().endswith('.mp4'):
        print("❌ Error: Input file must be in MP4 format")
        sys.exit(1)
    
    # Set default voice if not specified
    if not args.voice:
        if args.language == "french":
            args.voice = "fr-FR-DeniseNeural"
        else:  # spanish
            args.voice = "es-MX-DaliaNeural"
    
    # Set default output path if not specified
    if not args.output:
        input_path = Path(args.input)
        args.output = f"{input_path.stem}_{args.language}_translated.mp4"
    
    print(f"🎬 Video Translator Demo")
    print(f"📁 Input: {args.input}")
    print(f"🌍 Language: {args.language.title()}")
    print(f"🗣️ Voice: {args.voice}")
    print(f"⚡ Rate: {args.rate}")
    print(f"📤 Output: {args.output}")
    print()
    
    try:
        if args.language == "french":
            print("🇫🇷 Starting French translation...")
            # Import and use French translation functions
            from English_To_French import (
                generate_transcript,
                parse_transcript,
                create_synchronized_audio,
                merge_audio_with_video,
                translate_text_to_french
            )
        else:  # spanish
            print("🇪🇸 Starting Spanish translation...")
            # Import and use Spanish translation functions
            from English_To_Spanish import (
                generate_transcript,
                parse_transcript,
                create_synchronized_audio,
                merge_audio_with_video,
                translate_text_to_spanish
            )
        
        print("✅ Translation completed successfully!")
        print(f"📥 Output saved to: {args.output}")
        
    except ImportError as e:
        print(f"❌ Import Error: {e}")
        print("Make sure all dependencies are installed: pip install -r requirements.txt")
        sys.exit(1)
    except Exception as e:
        print(f"❌ Translation Error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
