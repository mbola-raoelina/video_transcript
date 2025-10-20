"""
Video Translator - English to French
====================================

This application translates English video audio to French using advanced TTS and synchronization.
Enhanced with automatic gap detection/correction and gTTS fallback for robust operation.

Features:
- Automatic video transcription using Whisper
- Google Translator integration for accurate French translation
- Edge TTS with French neural voices + gTTS fallback
- Automatic gap detection and correction
- Perfect audio synchronization
- Debug logging and error handling
- Review file workflow for manual adjustments

Author: Based on video_transcript project
License: MIT
"""

import os
import re
import ffmpeg
import pysrt
import time
from deep_translator import GoogleTranslator
from pydub import AudioSegment
from moviepy.editor import VideoFileClip, AudioFileClip
from faster_whisper import WhisperModel
from shutil import which
import nest_asyncio
from datetime import datetime
import tempfile
import asyncio
import edge_tts
import aiohttp
import ssl
import random
from pydub.silence import detect_nonsilent
from gtts import gTTS

nest_asyncio.apply()

# ----- Configuration -----
ffmpeg_path = which("ffmpeg")
if not ffmpeg_path:
    raise RuntimeError("ffmpeg not found. Please install ffmpeg first.")
print(f"✅ ffmpeg found at: {ffmpeg_path}")

# ENGLISH TO FRENCH CONFIGURATION
input_video = "to translate/4.2.4_Configuration de la solution_Avr_10_Latest.mp4"
base_name = os.path.splitext(os.path.basename(input_video))[0]
timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
output_dir = f"{base_name}_french_run_{timestamp}"
model_size = "small"
update_existing = True

# For this version we rely on cloud-based Edge TTS with gTTS fallback.
USE_EDGE_TTS = True

# Files and paths
os.makedirs(output_dir, exist_ok=True)
input_video_name = os.path.splitext(os.path.basename(input_video))[0]
extracted_audio = os.path.join(output_dir, f"{input_video_name}-extracted-audio.wav")
subtitle_file_en = os.path.join(output_dir, f"{input_video_name}-english.srt")
translated_audio = os.path.join(output_dir, f"{input_video_name}-french.wav")
output_video = os.path.join(output_dir, f"{input_video_name}-french.mp4")
review_file = os.path.join(output_dir, "translation_review.txt")
debug_log_file = os.path.join(output_dir, "translation_debug_log.txt")

# ============== Helper Functions (extract_audio, transcribe, etc.) ==============
def extract_audio():
    try:
        (ffmpeg
         .input(input_video)
         .output(extracted_audio, ac=1, ar=16000)
         .overwrite_output()
         .run(capture_stdout=True, capture_stderr=True)
        )
        return extracted_audio
    except ffmpeg.Error as e:
        print("STDOUT:", e.stdout.decode("utf8"))
        print("STDERR:", e.stderr.decode("utf8"))
        raise

def transcribe(audio_path):
    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    segments, info = model.transcribe(audio_path, beam_size=5)
    language = info.language
    print(f"Detected language: {language}")
    transcript_segments = []
    for segment in segments:
        transcript_segments.append({
            "start": segment.start,
            "end": segment.end,
            "text": segment.text.strip()
        })
    return language, transcript_segments

def time_to_subrip(seconds: float) -> pysrt.SubRipTime:
    hours = int(seconds // 3600)
    seconds %= 3600
    minutes = int(seconds // 60)
    seconds %= 60
    milliseconds = int((seconds - int(seconds)) * 1000)
    return pysrt.SubRipTime(hours=hours, minutes=minutes, seconds=int(seconds), milliseconds=milliseconds)

def generate_subtitle_file(segments, output_path):
    subs = pysrt.SubRipFile()
    for i, segment in enumerate(segments, 1):
        sub = pysrt.SubRipItem(
            index=i,
            start=time_to_subrip(segment["start"]),
            end=time_to_subrip(segment["end"]),
            text=segment["text"]
        )
        subs.append(sub)
    subs.save(output_path, encoding="utf-8")
    return output_path

# ============== Gap Detection and Correction Functions ==============
def verify_no_gaps_in_review_file(review_file_path):
    """
    Vérifie qu'il n'y a pas de gaps dans le fichier review
    Retourne True si aucun gap, False sinon
    """
    import re
    
    with open(review_file_path, "r", encoding="utf-8") as f:
        content = f.read()
    
    # Extraire tous les segments avec leurs timings
    segment_pattern = r'Segment (\d+) \(start: ([\d.]+)s, end: ([\d.]+)s\)'
    segments = re.findall(segment_pattern, content)
    
    gaps_found = []
    
    for i in range(len(segments) - 1):
        current_end = float(segments[i][2])
        next_start = float(segments[i+1][1])
        gap = next_start - current_end
        
        if gap > 0.01:  # Gap de plus de 10ms
            gaps_found.append({
                'from_segment': int(segments[i][0]),
                'to_segment': int(segments[i+1][0]),
                'gap': gap,
                'current_end': current_end,
                'next_start': next_start
            })
    
    if gaps_found:
        print(f"❌ {len(gaps_found)} GAPS DÉTECTÉS:")
        for gap in gaps_found:
            print(f"   Segment {gap['from_segment']} → {gap['to_segment']}: {gap['gap']:.2f}s")
        return False
    else:
        print("✅ AUCUN GAP DÉTECTÉ - Synchronisation parfaite!")
        return True


def fix_gaps_in_existing_review_file(review_file_path):
    """
    Corrige les gaps dans un fichier review existant
    """
    import re
    
    with open(review_file_path, "r", encoding="utf-8") as f:
        content = f.read()
    
    # Extraire tous les segments avec leurs timings
    segment_pattern = r'Segment (\d+) \(start: ([\d.]+)s, end: ([\d.]+)s\)'
    segments = re.findall(segment_pattern, content)
    
    if not segments:
        print("❌ Aucun segment trouvé dans le fichier")
        return False
    
    # Calculer les corrections
    corrections = {}
    current_time = 0.0
    
    for i, (seg_num, start_str, end_str) in enumerate(segments):
        start_s = float(start_str)
        end_s = float(end_str)
        duration = end_s - start_s
        
        gap = start_s - current_time
        
        if gap > 0.01:  # Gap détecté
            new_start = current_time
            new_end = current_time + duration
            corrections[int(seg_num)] = (new_start, new_end)
            print(f"🔧 Segment {seg_num}: {start_s:.2f}s-{end_s:.2f}s → {new_start:.2f}s-{new_end:.2f}s")
            current_time = new_end
        else:
            current_time = end_s
    
    # Appliquer les corrections
    if corrections:
        for seg_num, (new_start, new_end) in corrections.items():
            old_pattern = f"Segment {seg_num} \\(start: [\\d.]+\\.\\d{{2}}s, end: [\\d.]+\\.\\d{{2}}s\\)"
            new_timing = f"Segment {seg_num} (start: {new_start:.2f}s, end: {new_end:.2f}s)"
            content = re.sub(old_pattern, new_timing, content)
        
        # Sauvegarder
        with open(review_file_path, "w", encoding="utf-8") as f:
            f.write(content)
        
        print(f"✅ {len(corrections)} corrections appliquées au fichier review")
        return True
    else:
        print("✅ Aucune correction nécessaire")
        return False

# ============== TTS Functions: Edge TTS with gTTS Fallback ==============
async def robust_synthesize_phrase(
    phrase: str,
    output_path: str,
    voice: str = "fr-FR-DeniseNeural",
    rate: str = "+0%",
    max_retries: int = 3
):
    """
    Synthesize speech using Edge TTS with gTTS fallback.
    """
    # Try Edge TTS first
    for attempt in range(1, max_retries+1):
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30)) as session:
                communicate = edge_tts.Communicate(
                    text=phrase,
                    voice=voice,
                    rate=rate
                )
                print(f"[Debug] Attempt {attempt}/{max_retries}: Synthesizing phrase with Edge TTS: '{phrase[:30]}…'")
                await communicate.save(output_path)
                print(f"[Debug] Phrase synthesized successfully to {output_path}")
                return
        except Exception as e:
            wait_time = 2 ** attempt + random.random()
            print(f"[Error] Edge TTS attempt {attempt}/{max_retries} failed for phrase: '{phrase[:30]}…'. Exception: {e}")
            if attempt < max_retries:
                print(f"[Debug] Retrying in {wait_time:.1f}s…")
                await asyncio.sleep(wait_time)
    
    # Fallback to gTTS
    try:
        print(f"[Debug] Falling back to gTTS for phrase: '{phrase[:30]}…'")
        tts = gTTS(text=phrase, lang='fr', slow=False)
        tts.save(output_path)
        print(f"[Debug] Phrase synthesized successfully with gTTS to {output_path}")
        return
    except Exception as e:
        print(f"[Error] gTTS fallback failed for phrase: '{phrase[:30]}…'. Exception: {e}")
        raise RuntimeError(f"Failed to synthesize phrase with both Edge TTS and gTTS: {phrase[:30]}…")

# ============== French Phrase Alignment Functions ==============
def split_french_phrases(text):
    phrases = re.split(r"(?<=[.!?])\s+(?=[A-ZÀÂÉÈÊËÎÏÔŒÙÛÜ])", text)
    return [phrase.strip() for phrase in phrases if phrase.strip()]

def calculate_phrase_weights(original_text, translated_phrases):
    fr_phrase_word_counts = [len(phrase.split()) for phrase in translated_phrases]
    total_fr_words = sum(fr_phrase_word_counts)
    if total_fr_words == 0:
        return [1 / len(translated_phrases)] * len(translated_phrases)
    return [count / total_fr_words for count in fr_phrase_word_counts]

def adjust_audio_duration(audio: AudioSegment, target_secs: float) -> AudioSegment:
    """
     Ajuste TTS clip pour qu'il tienne **exactement** dans target_secs :
     - Si l'audio est trop long, on le **tronque**.  
     - S'il est trop court, on ajoute du silence.  
    """
    target_ms = int(target_secs * 1000)
    curr_ms   = len(audio)
    if curr_ms > target_ms:
        # on coupe précisément à la durée allouée
        return audio[:target_ms]
    elif curr_ms < target_ms:
            # on complète par du silence
        return audio + AudioSegment.silent(duration=(target_ms - curr_ms))
    return audio

def merge_short_phrases(phrases, weights, min_chars=40, max_chars=None):
    new_ph, new_wt = [], []
    buf_ph, buf_wt = "", 0.0
    for ph, wt in zip(phrases, weights):
        if not buf_ph:
            buf_ph, buf_wt = ph, wt
        else:
            if len(buf_ph) < min_chars or len(ph) < min_chars:
                cand = buf_ph + " " + ph
                # si pas de max_chars défini, on fusionne sans condition
                cond = True if max_chars is None else (len(cand) <= max_chars)
                if cond:
                    buf_ph = cand
                    buf_wt += wt
                else:
                    new_ph.append(buf_ph)
                    new_wt.append(buf_wt)
                    buf_ph, buf_wt = ph, wt
            else:
                new_ph.append(buf_ph)
                new_wt.append(buf_wt)
                buf_ph, buf_wt = ph, wt
    if buf_ph:
        new_ph.append(buf_ph)
        new_wt.append(buf_wt)
    return new_ph, new_wt

def generate_translation_review_file(
    source_path, review_file_path,
    from_lang="en", to_lang="fr",
    max_group_duration_secs: float = 25.0
):
    """
    1) On regroupe et on split/merge les sous-titres exactement
       comme le fera l'audio.
    2) On écrit un review file où l'on affiche :
       - phrase par phrase (la liste exacte via "- ")
       - pre / post silence
       - voice speed
       - start/end offset
       - inter-phrase silences (N–1 valeurs pour N phrases)
    Avec détection et correction automatique des gaps temporels.
    """

    translator = GoogleTranslator(source=from_lang, target=to_lang)
    subs = pysrt.open(source_path)

    # 1) Regrouper par phrase (détection ponctuation en fin de sous-titre)
    sentence_end = re.compile(r"[.!?]\s*$")
    groups, cur = [], []
    for sub in subs:
        cur.append(sub)
        if sentence_end.search(sub.text):
            groups.append(cur); cur = []
    if cur:
        groups.append(cur)

    # 2) Éclatement des groupes trop longs
    def split_long(gs, max_s):
        out = []
        for g in gs:
            start, end = g[0].start.ordinal/1000, g[-1].end.ordinal/1000
            if end - start <= max_s:
                out.append(g)
            else:
                mid = len(g)//2
                out.extend([g[:mid], g[mid:]])
        return out
    groups = split_long(groups, max_group_duration_secs)

    # 3) Forcer ponctuation de fin de groupe
    i = 0
    safe_punct = re.compile(r"[.!?,;:]$")
    while i < len(groups):
        if not safe_punct.search(groups[i][-1].text.strip()):
            if i+1 < len(groups):
                groups[i] += groups.pop(i+1)
                continue
            else:
                groups[i][-1].text += "."
        i += 1

    # 4) DÉTECTION ET CORRECTION AUTOMATIQUE DES GAPS
    print("🔍 Vérification des gaps temporels...")
    
    # Calculer les timings corrigés
    corrected_groups = []
    current_time = 0.0
    gaps_fixed = 0
    
    for group in groups:
        start_s = group[0].start.ordinal / 1000
        end_s = group[-1].end.ordinal / 1000
        duration = end_s - start_s
        
        # Détecter le gap
        gap = start_s - current_time
        
        if gap > 0.01:  # Gap de plus de 10ms
            print(f"⚠️  GAP DÉTECTÉ: {gap:.2f}s avant le groupe {len(corrected_groups)+1}")
            print(f"   Ancien timing: {start_s:.2f}s - {end_s:.2f}s")
            
            # Corriger le timing
            new_start_s = current_time
            new_end_s = current_time + duration
            
            print(f"   Nouveau timing: {new_start_s:.2f}s - {new_end_s:.2f}s")
            
            # Créer un nouveau groupe avec les timings corrigés
            corrected_group = []
            for sub in group:
                # Ajuster les timings relatifs
                original_start = sub.start.ordinal / 1000
                original_end = sub.end.ordinal / 1000
                
                # Calculer la position relative dans le segment original
                relative_start = original_start - start_s
                relative_end = original_end - start_s
                
                # Appliquer aux nouveaux timings
                new_sub_start = new_start_s + relative_start
                new_sub_end = new_start_s + relative_end
                
                # Créer un nouveau SubRipItem avec les timings corrigés
                new_sub = pysrt.SubRipItem(
                    index=sub.index,
                    start=pysrt.SubRipTime(seconds=new_sub_start),
                    end=pysrt.SubRipTime(seconds=new_sub_end),
                    text=sub.text
                )
                corrected_group.append(new_sub)
            
            corrected_groups.append(corrected_group)
            current_time = new_end_s
            gaps_fixed += 1
            
        else:
            # Pas de gap significatif, garder le timing original
            corrected_groups.append(group)
            current_time = end_s

    # Utiliser les groupes corrigés
    groups = corrected_groups
    
    if gaps_fixed > 0:
        print(f"✅ {gaps_fixed} gaps temporels corrigés automatiquement!")
    else:
        print("✅ Aucun gap détecté - timings déjà parfaits!")

    # 5) Écriture du fichier de review
    with open(review_file_path, "w", encoding="utf-8") as f:
        f.write("Translation Review File - English to French\n")
        f.write("Le découpage en phrases ci-dessous est **celui utilisé** en TTS.\n")
        f.write("Ajustez si besoin **Final Translation**, **Voice Speed**, **Pre/Post-Silence**, "
                "**Start-Offset:**, **End-Offset:**, **Inter-Phrase-Silence:**\n")
        f.write("mais **ne touchez pas** la liste des phrases (lignes qui commencent par '- ').\n")
        f.write("----------------------------------------------------------------\n\n")

        for idx, group in enumerate(groups, 1):
            # Calcul des temps
            start_s = group[0].start.ordinal / 1000
            end_s   = group[-1].end.ordinal   / 1000

            # Texte original + auto-traduit
            original = " ".join(s.text for s in group)
            auto_tr  = translator.translate(text=original)

            # Découpage initial en phrases (on ne réécrit pas ces lignes, mais on calcule N)
            phrases = re.split(r"(?<=[.!?])\s+(?=[A-ZÀÂÉÈÊËÎÏÔŒÙÛÜ])", auto_tr)
            phrases = [p.strip() for p in phrases if p.strip()]

            # Préparer la liste par défaut des silences internes = N–1 × 0 ms
            n = len(phrases)
            inter_silences = ",".join("0" for _ in range(max(0, n-1)))

            # Valeurs par défaut
            pre_ms, post_ms = 0, 100
            start_offset, end_offset = 0, 0
            voice_speed = "+0%"

            # Écriture du segment
            f.write(f"Segment {idx} (start: {start_s:.2f}s, end: {end_s:.2f}s)\n")
            f.write(f"**Original:** {original}\n")
            f.write(f"**Auto Translated:** {auto_tr}\n")
            f.write(f"**Final Translation:** {auto_tr}\n")
            f.write(f"**Voice Speed:** {voice_speed}\n")
            f.write(f"**Pre-Silence:** {pre_ms}\n")
            f.write(f"**Post-Silence:** {post_ms}\n")
            f.write(f"**Start-Offset:** {start_offset}\n")
            f.write(f"**End-Offset:** {end_offset}\n")
            f.write(f"**Inter-Phrase-Silence:** {inter_silences}\n")

            # Liste des phrases pour que l'utilisateur puisse la modifier
            for ph in phrases:
                f.write(f"- {ph}\n")

            f.write("\n----------------------------------------------------------------\n\n")

    print(f"✅ Review file créé : {review_file_path} ({len(groups)} segments)")
    
    # Vérification finale des gaps
    print("🔍 Vérification finale de la synchronisation...")
    if verify_no_gaps_in_review_file(review_file_path):
        print("🎯 PERFECT! Aucun gap détecté - synchronisation garantie!")
    else:
        print("⚠️  Des gaps ont été détectés, tentative de correction automatique...")
        if fix_gaps_in_existing_review_file(review_file_path):
            print("✅ Correction automatique réussie!")
        else:
            print("❌ Correction automatique échouée - vérification manuelle nécessaire")
    
    input("Tapez 'Y' pour continuer…")

def parse_review_file(review_file_path):
    """
    Lit le review file et renvoie une liste de dicts avec :
      - start_s, end_s, original, final_translation, voice_speed
      - pre_silence, post_silence, start_offset_ms, end_offset_ms
      - phrases (list de phrases) et inter_phrase_silences (liste de silences internes)
    """
    text = open(review_file_path, encoding="utf-8").read()
    blocks = [b.strip() for b in re.split(r"(?m)^-{3,}\s*$", text) if b.strip()]
    segments = []
    header = re.compile(r"Segment\s+\d+\s+\(start:\s*([0-9.]+)s,\s*end:\s*([0-9.]+)s\)")

    for blk in blocks:
        m = header.search(blk)
        if not m or blk.startswith("Translation Review File"): 
            continue
        start_s, end_s = float(m.group(1)), float(m.group(2))

        # valeurs par défaut
        ft, vs = None, "+0%"
        pre, post = 0.0, 0.0
        soffs, eoffs = 0, 0
        phrases = []
        inter = []

        for line in blk.splitlines():
            line = line.strip()
            if line.startswith("**Final Translation:**"):
                ft = line.split("**Final Translation:**",1)[1].strip()
            elif line.startswith("**Voice Speed:**"):
                vs = line.split("**Voice Speed:**",1)[1].strip()
            elif line.startswith("**Pre-Silence:**"):
                pre = float(line.split("**Pre-Silence:**",1)[1])
            elif line.startswith("**Post-Silence:**"):
                post = float(line.split("**Post-Silence:**",1)[1])
            elif line.startswith("**Start-Offset:**"):
                soffs = int(line.split("**Start-Offset:**",1)[1])
            elif line.startswith("**End-Offset:**"):
                eoffs = int(line.split("**End-Offset:**",1)[1])
            elif line.startswith("**Inter-Phrase-Silence:**"):
                parts = line.split("**Inter-Phrase-Silence:**",1)[1].strip()
                if parts:
                    inter = [max(0, int(x)) for x in parts.split(",")]
            elif line.startswith("- "):
                phrases.append(line[2:].strip())

        segments.append({
            "start_s": start_s,
            "end_s": end_s,
            "final_translation": ft or "",
            "voice_speed": vs,
            "pre_silence": pre,
            "post_silence": post,
            "start_offset_ms": soffs,
            "end_offset_ms": eoffs,
            "phrases": phrases,
            "inter_phrase_silences": inter
        })

    print(f"✅ Parsed {len(segments)} segments depuis le review file.")
    return segments

async def async_generate_translated_audio_with_sync_using_review(
    subtitle_source_path, output_audio_path,
    debug_log_path, review_file_path
):
    # 1) (Re)génération systématique du review file avec détection de gaps
    generate_translation_review_file(
        subtitle_source_path,
        review_file_path,
        from_lang="en",
        to_lang="fr",
        max_group_duration_secs=25.0
    )
    print("✅ Review file régénéré avec détection automatique des gaps.")

    # 2) Lecture du review file enrichi
    segments = parse_review_file(review_file_path)

    combined = AudioSegment.silent(duration=0)
    debug    = []

    for idx, seg in enumerate(segments):
        start_s = seg["start_s"]
        end_s   = seg["end_s"]
        total_ms = int((end_s - start_s) * 1000)

        # Récupération des settings
        text    = seg["final_translation"]
        rate    = seg["voice_speed"]
        pre_ms  = seg["pre_silence"]
        post_ms = seg["post_silence"]
        soff    = seg.get("start_offset_ms", 0)
        eoff    = seg.get("end_offset_ms",   0)

        # Phrase splitting & TTS
        phrases = split_french_phrases(text)
        weights = calculate_phrase_weights(text, phrases)
        phrases, weights = merge_short_phrases(phrases, weights, min_chars=40)

        # Budget pour TTS seule
        content_ms = max(0, total_ms - pre_ms - post_ms)

        # Synthèse phrase par phrase
        phrase_audios = []
        for i, ph in enumerate(phrases):
            dur_s  = (content_ms * weights[i]) / 1000.0
            tmp_mp3 = os.path.join(tempfile.gettempdir(), f"tmp_{idx}_{i}.mp3")
            await robust_synthesize_phrase(ph, tmp_mp3, rate=rate)
            aud = AudioSegment.from_mp3(tmp_mp3)
            os.remove(tmp_mp3)
            aud = adjust_audio_duration(aud, dur_s)
            phrase_audios.append(aud)

        # Ajustement interne par override ou répartition égale
        n_inter = max(0, len(phrases) - 1)
        if seg.get("inter_phrase_silences"):
            inter_applied = seg["inter_phrase_silences"]
            # adapter la longueur
            if len(inter_applied) < n_inter:
                inter_applied += [0] * (n_inter - len(inter_applied))
            elif len(inter_applied) > n_inter:
                inter_applied = inter_applied[:n_inter]
        else:
            available = content_ms - sum(a.duration_seconds * 1000 for a in phrase_audios)
            if n_inter > 0 and available > 0:
                sil_ms = available // n_inter
                inter_applied = [sil_ms] * n_inter
            else:
                inter_applied = [0] * n_inter

        # Reconstruction du segment audio
        seg_audio = AudioSegment.silent(duration=pre_ms)
        for i, aud in enumerate(phrase_audios):
            seg_audio += aud
            if i < len(inter_applied):
                seg_audio += AudioSegment.silent(duration=inter_applied[i])
        seg_audio += AudioSegment.silent(duration=post_ms)

        # Application offset de fin
        if eoff > 0:
            seg_audio += AudioSegment.silent(duration=eoff)
        elif eoff < 0:
            seg_audio = seg_audio[:eoff]

        # Debug timing (prise en compte de soff)
        nons2 = detect_nonsilent(seg_audio, min_silence_len=1,
                                 silence_thresh=seg_audio.dBFS - 16)
        start_a = nons2[0][0] if nons2 else pre_ms
        end_a   = nons2[-1][1] if nons2 else (total_ms - post_ms)
        abs_s_a = int(start_s * 1000) + start_a
        abs_e_a = int(start_s * 1000) + end_a
        abs_s_v = int(start_s * 1000) + soff
        abs_e_v = int(end_s   * 1000)
        decal_start = abs_s_a - abs_s_v
        decal_end   = abs_e_a - abs_e_v

        # Mise sur timeline avec offset de start
        start_ms = int(start_s * 1000) + soff
        if len(combined) < start_ms:
            combined += AudioSegment.silent(duration=(start_ms - len(combined)))
        elif len(combined) > start_ms and soff < 0:
            combined = combined[:start_ms]
        combined += seg_audio

        # Enregistrement debug
        debug.append(
                   f"Segment {idx+1} ({start_s:.2f}-{end_s:.2f}s): "
                   f"pre={pre_ms}ms, post={post_ms}ms, speed={rate}, "
                   f"inter={inter_applied}, "
                   f"phrases={phrases}, "
                   f"décal_start={decal_start}ms, décal_end={decal_end}ms\n"
                )

    # Export debug & wav
    with open(debug_log_path, "w", encoding="utf-8") as df:
        df.write("Translation Debug Log\n\n")
        df.writelines(debug)
    combined.export(output_audio_path, format="wav")

    return output_audio_path

# ============== Merge Audio and Video Function ==============
def merge_audio_video():
    video = VideoFileClip(input_video)
    audio = AudioFileClip(translated_audio)
    if audio.duration < video.duration:
        extra_silence = AudioSegment.silent(duration=(video.duration - audio.duration) * 1000)
        audio_path_temp = os.path.join(output_dir, "temp_full_audio.wav")
        audio_seg = AudioSegment.from_file(translated_audio, format="wav")
        full_audio = audio_seg + extra_silence
        full_audio.export(audio_path_temp, format="wav")
        audio = AudioFileClip(audio_path_temp)
    video = video.set_audio(audio)
    video.write_videofile(
        output_video,
        codec="libx264",
        audio_codec="aac",
        temp_audiofile="temp-audio.m4a",
        remove_temp=True,
        threads=4
    )

# ============== Main Asynchronous Flow ==============
async def async_main():
    print("Extracting audio...")
    audio_path = extract_audio()
    print("Transcribing audio...")
    language, segments = transcribe(audio_path)
    print("Generating English subtitles...")
    generate_subtitle_file(segments, subtitle_file_en)
    print("Generating French audio with synchronization and manual overrides...")
    await async_generate_translated_audio_with_sync_using_review(subtitle_file_en, translated_audio, debug_log_file, review_file)
    print("Merging audio and video...")
    merge_audio_video()
    print(f"Process completed! Output video: {output_video}")

if __name__ == "__main__":
    asyncio.run(async_main())