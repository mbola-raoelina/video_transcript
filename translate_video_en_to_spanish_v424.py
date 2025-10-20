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
# import edge_tts  # Temporarily disabled due to 401 errors
from gtts import gTTS
import aiohttp
import ssl
import random
from pydub.silence import detect_nonsilent
from pydub.silence import detect_silence

# (Assurez-vous que robust_synthesize_phrase est importé et synchrone ici,
#  ou adaptez-le en appelant un TTS synchrone de votre choix.)

nest_asyncio.apply()

# ----- Configuration -----
ffmpeg_path = which("ffmpeg")
if not ffmpeg_path:
    raise RuntimeError("ffmpeg not found. Please install ffmpeg first.")
print(f"✅ ffmpeg found at: {ffmpeg_path}")

# ENGLISH TO MEXICAN SPANISH CONFIGURATION - VERSION 424
input_video = "to translate/4.2.2_Flux de navigation_Avr_08_Latest.mp4"
base_name = os.path.splitext(os.path.basename(input_video))[0]
timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
output_dir = f"{base_name}_spanish_run_{timestamp}"
model_size = "small"
update_existing = True

# For this version we rely on cloud-based Edge TTS.
USE_EDGE_TTS = True

# Files and paths - Updated for Spanish
os.makedirs(output_dir, exist_ok=True)
input_video_name = os.path.splitext(os.path.basename(input_video))[0]
extracted_audio = os.path.join(output_dir, f"{input_video_name}-extracted-audio.wav")
subtitle_file_en = os.path.join(output_dir, f"{input_video_name}-english.srt")
translated_audio = os.path.join(output_dir, f"{input_video_name}-spanish.wav")
output_video = os.path.join(output_dir, f"{input_video_name}-spanish.mp4")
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

# ============== Translation & Review Functions ==============

def split_long_groups(groups, max_group_duration_secs):
    """
    For each group (list of SubRipItems), if its duration > max_group_duration_secs,
    split it at the *last* subtitle in that group whose text ends in punctuation
    (.,!? or comma) before the duration threshold.
    Falls back to a simple split if no such "safe" break exists.
    """
    new_groups = []
    for group in groups:
        start_s = group[0].start.ordinal / 1000
        end_s   = group[-1].end.ordinal   / 1000
        total   = end_s - start_s

        # if already shorter than threshold, keep it
        if total <= max_group_duration_secs:
            new_groups.append(group)
            continue

        # otherwise walk through, tracking safe_breaks
        temp = []
        temp_start = start_s
        last_safe_idx = None
        for idx, item in enumerate(group):
            temp.append(item)
            # mark this idx if it ends in punctuation or comma
            if re.search(r"[.,!?]$", item.text.strip()):
                last_safe_idx = idx

            current_end = item.end.ordinal / 1000
            if (current_end - temp_start) >= max_group_duration_secs:
                # if we have a safe break before or at idx, split there
                if last_safe_idx is not None:
                    # emit group up through last_safe_idx
                    safe_group = temp[: last_safe_idx+1 ]
                    new_groups.append(safe_group)
                    # restart temp from the items after safe_idx
                    temp = temp[last_safe_idx+1 :]
                    temp_start = temp[0].start.ordinal / 1000 if temp else current_end
                else:
                    # no safe break—just split at current idx
                    new_groups.append(temp)
                    temp = []
                    temp_start = current_end

                # reset safe marker
                last_safe_idx = None

        # anything left over
        if temp:
            new_groups.append(temp)

    return new_groups


def validate_audio_duration(original_segment, translated_audio):
    """Compares original video duration with generated audio"""
    video_dur = original_segment['end'] - original_segment['start']
    audio_dur = translated_audio.duration_seconds
    
    if abs(video_dur - audio_dur) > 0.5:  # 500ms tolerance
        compensation = (video_dur - audio_dur) * 1000  # ms
        if compensation > 0:
            return AudioSegment.silent(duration=compensation)
        else:
            return translated_audio[:int(compensation*1000)]  # ms to samples
    return translated_audio

def generate_phrase_audio(text, voice_speed):
    raw_audio = edge_tts.Communicate(text).audio
    processed = apply_speed_adjustment(raw_audio, voice_speed)
    
    # Detect and preserve natural phrase endings
    non_silent = detect_nonsilent(processed, min_silence_len=50, silence_thresh=-40)
    if non_silent:
        end_pad = 150  # Minimum ending padding
        new_end = max(non_silent[-1][1] + end_pad, len(processed))
        return processed[:new_end]
    return processed


def apply_speed_adjustment(raw_audio, speed_setting):
    speed_factor = 1 + (int(speed_setting.strip('%')) / 100)
    sped_up = raw_audio.speedup(
        playback_speed=speed_factor,
        chunk_size=150,
        crossfade=25
    )
    
    # Calculate duration difference
    original_dur = len(raw_audio)
    new_dur = len(sped_up)
    compensation = original_dur - new_dur
    
    if compensation > 0:
        return sped_up + AudioSegment.silent(duration=compensation)
    return sped_up


def parse_review_overrides(review_file_path):
    text   = open(review_file_path, "r", encoding="utf-8").read()
    # split on any line of 3+ hyphens
    blocks = re.split(r"(?m)^-{3,}\s*$", text)

    overrides = []
    for idx, blk in enumerate(blocks, start=1):
        blk = blk.strip()
        if not blk or blk.startswith("Translation Review File"):
            continue

        # defaults
        ft       = None
        vs       = "+0%"
        pre_ms   = 0.0
        post_ms  = 100.0
        inter_ms = []

        for line in blk.splitlines():
            if line.startswith("**Final Translation:**"):
                ft = line.split("**Final Translation:**",1)[1].strip()
            elif line.startswith("**Voice Speed:**"):
                vs = line.split("**Voice Speed:**",1)[1].strip()
            elif line.startswith("**Pre-Silence:**"):
                try: pre_ms = float(line.split("**Pre-Silence:**",1)[1])
                except: print(f"[Warn] Seg {idx}: bad Pre-Silence")
            elif line.startswith("**Post-Silence:**"):
                try: post_ms = float(line.split("**Post-Silence:**",1)[1])
                except: print(f"[Warn] Seg {idx}: bad Post-Silence")
            elif line.startswith("**Inter-Phrase-Silence:**"):
                            parts = line.split("**Inter-Phrase-Silence:**",1)[1].strip()
                            if parts:
                                try:
                                    # Force negative values to 0 and limit to 5000ms max
                                    raw = [float(x) for x in parts.split(",")]
                                    inter_ms = [ max(0, min(x, 5000)) for x in raw ]
                                except ValueError:
                                    print(f"[Warning] Segment {idx}: invalid Inter-Phrase-Silence list")
                                    inter_ms = []

        if ft is None:
            print(f"[Warn] Seg {idx}: no Final Translation—will use source text.")

        overrides.append({
            "final_translation":      ft,
            "voice_speed":            vs,
            "pre_silence":            pre_ms,
            "post_silence":           post_ms,
            "inter_phrase_silences":  inter_ms
        })

    print("Parsed review overrides:")
    for i,o in enumerate(overrides,1):
        print(f"  Seg {i}: final={'OK' if o['final_translation'] else '<none>'}, "
              f"speed={o['voice_speed']}, pre={o['pre_silence']}ms, post={o['post_silence']}ms, "
              f"inter={o['inter_phrase_silences']}")
    return overrides


def enforce_punctuation_boundaries(groups):
    """Ensure groups end with proper punctuation"""
    i = 0
    safe_punctuation = r"[.!?,;:]$"
    while i < len(groups):
        last_text = groups[i][-1].text.strip()
        if not re.search(safe_punctuation, last_text):
            if i+1 < len(groups):
                groups[i] += groups.pop(i+1)
            else:  # Add artificial pause for final group
                groups[i][-1].text += "."
        else:
            i += 1
    return groups



# ============== Audio Synchronization Functions ==============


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


# ============== Spanish Phrase Alignment Functions ==============
def split_spanish_phrases(text):
    phrases = re.split(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÑ])", text)
    return [phrase.strip() for phrase in phrases if phrase.strip()]

def calculate_phrase_weights(original_text, translated_phrases):
    es_phrase_word_counts = [len(phrase.split()) for phrase in translated_phrases]
    total_es_words = sum(es_phrase_word_counts)
    if total_es_words == 0:
        return [1 / len(translated_phrases)] * len(translated_phrases)
    return [count / total_es_words for count in es_phrase_word_counts]

# ============== TTS Functions: Edge TTS Only with Debug Logging ==============


def change_playback_speed(sound, speed=1.0):
    new_frame_rate = int(sound.frame_rate * speed)
    altered_sound = sound._spawn(sound.raw_data, overrides={"frame_rate": new_frame_rate})
    return altered_sound.set_frame_rate(sound.frame_rate)

# ============== Updated Async Audio Generation Function ==============


def validate_audio_timing(original_duration, translated_segment):
    total_audio_time = (
        translated_segment["pre_silence"] 
        + sum(translated_segment["inter_phrase_silences"]) 
        + translated_segment["post_silence"] 
        + (translated_segment["audio"].duration_seconds * 1000)
    )
    
    if total_audio_time > original_duration * 1000:
        raise ValueError(f"Audio overflow: {total_audio_time}ms vs {original_duration*1000}ms")
    elif total_audio_time < original_duration * 1000 * 0.95:
        print(f"Warning: Audio underflow by {original_duration*1000 - total_audio_time}ms")



def adjust_review_file_based_on_debug_log(debug_log_path: str, review_file_path: str):
    """
    Para cada segmento i :
      - Si décal_end es negativo de D ms, agregamos D ms a post_silence
      - Si décal_start es positivo de D ms, agregamos D ms a pre_silence
    Reescribimos el review_file con estos nuevos valores.
    """
    # 1) Parse del debug log
    decalages = {}  # idx -> (d_start, d_end)
    pattern = re.compile(r"Segment (\d+).*décal_start=(-?\d+)ms, décal_end=(-?\d+)ms")
    for line in open(debug_log_path, encoding="utf-8"):
        m = pattern.search(line)
        if m:
            idx = int(m.group(1))
            d_start, d_end = int(m.group(2)), int(m.group(3))
            decalages[idx] = (d_start, d_end)

    # 2) Leer todo el review file en memoria
    text = open(review_file_path, encoding="utf-8").read()
    blocks = re.split(r"(?m)^-{3,}\s*$", text)

    out = []
    for blk in blocks:
        if not blk.strip() or blk.startswith("Translation Review File"):
            out.append(blk)
            continue

        # encontrar el segmento
        header = re.search(r"Segment\s+(\d+)\s+\(", blk)
        if not header:
            out.append(blk); continue
        idx = int(header.group(1))
        d_start, d_end = decalages.get(idx, (0, 0))

        # reemplazar las líneas Pre-Silence / Post-Silence
        def repl_pre(m):
            old = float(m.group(1))
            new = max(0.0, old + d_start)
            return f"**Pre-Silence:** {new:.0f}"
        blk = re.sub(r"\*\*Pre-Silence:\*\*\s*([0-9.]+)", repl_pre, blk)

        def repl_post(m):
            old = float(m.group(1))
            # si d_end<0, audio es muy largo => tuvo que truncarse => no reducimos post
            # si d_end>0, audio muy corto => agregamos
            new = max(0.0, old + d_end)
            return f"**Post-Silence:** {new:.0f}"
        blk = re.sub(r"\*\*Post-Silence:\*\*\s*([0-9.]+)", repl_post, blk)

        out.append(blk)

    # 3) Reescribir el archivo
    with open(review_file_path, "w", encoding="utf-8") as f:
        f.write("\n---\n".join(out))
    print(f"✅ Review file ajustado según {debug_log_path}")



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


def generate_translation_review_file(
    source_path, review_file_path,
    from_lang="en", to_lang="es",
    max_group_duration_secs: float = 25.0
):
    """
    1) Agrupamos y dividimos/fusionamos los subtítulos exactamente
       como lo hará el audio.
    2) Escribimos un review file donde mostramos :
       - frase por frase (la lista exacta via "- ")
       - pre / post silence
       - voice speed
       - start/end offset
       - inter-phrase silences (N–1 valores para N frases)
       - measured-inter-phrase silences (duraciones reales TTS)
    """
    translator = GoogleTranslator(source=from_lang, target=to_lang)
    subs = pysrt.open(source_path)

    # 1) Agrupar por frase (detección puntuación al final del subtítulo)
    sentence_end = re.compile(r"[.!?]\s*$")
    groups, cur = [], []
    for sub in subs:
        cur.append(sub)
        if sentence_end.search(sub.text):
            groups.append(cur); cur = []
    if cur:
        groups.append(cur)

    # 2) División de grupos muy largos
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

    # 3) Forzar puntuación al final del grupo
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

    # 5) Escritura del archivo de revisión
    with open(review_file_path, "w", encoding="utf-8") as f:
        f.write("Translation Review File - English to Mexican Spanish\n")
        f.write("El corte en frases abajo es **el usado** en TTS.\n")
        f.write("Ajusta si necesario **Final Translation**, **Voice Speed**, **Pre/Post-Silence**, "
                "**Start-Offset:**, **End-Offset:**, **Inter-Phrase-Silence:**\n")
        f.write("El campo **Measured-Inter-Phrase-Silence:** indica la pausa real TTS detectada.\n")
        f.write("pero **no toques** la lista de frases (líneas que empiezan con '- ').\n")
        f.write("----------------------------------------------------------------\n\n")

        for idx, group in enumerate(groups, 1):
            start_s = group[0].start.ordinal / 1000
            end_s   = group[-1].end.ordinal   / 1000

            original = " ".join(s.text for s in group)
            auto_tr  = translator.translate(text=original)

            # división de frases para español
            phrases = re.split(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÑ])", auto_tr)
            phrases = [p.strip() for p in phrases if p.strip()]

            # silencios internos por defecto
            n = len(phrases)
            inter_silences = ",".join("0" for _ in range(max(0, n-1)))

            # valores por defecto
            pre_ms, post_ms = 0, 100
            start_offset, end_offset = 0, 0
            voice_speed = "+0%"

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
            for ph in phrases:
                f.write(f"- {ph}\n")

            # ——— Medición de silencios "naturales" entre frases ———
            try:
                # 1) Síntesis rápida del segmento completo
                tmp_all = os.path.join(tempfile.gettempdir(), f"tts_segment_{idx}.mp3")
                asyncio.run(robust_synthesize_phrase(auto_tr, tmp_all, rate=voice_speed))
                raw = AudioSegment.from_mp3(tmp_all)
                os.remove(tmp_all)

                # 2) Detección de silencios ≥ 50 ms (capturamos todos)
                raw_sil = detect_silence(
                    raw,
                    min_silence_len=200,
                    silence_thresh=raw.dBFS - 16
                )
                # 3) Solo guardamos los N–1 más largos, en orden cronológico
                #    para corresponder a las N frases
                n_breaks = max(0, len(phrases) - 1)
                # calcular (duración, posición) para cada pausa
                durs_pos = [(end - start, start) for start, end in raw_sil]
                # seleccionar los N–1 más largos
                longest = sorted(durs_pos, key=lambda x: x[0], reverse=True)[:n_breaks]
                # poner en orden temporal
                longest.sort(key=lambda x: x[1])
                measured = [dur for dur, _ in longest]

                f.write(f"**Measured-Inter-Phrase-Silence:** {','.join(str(x) for x in measured)}\n")
            except Exception:
                f.write(f"**Measured-Inter-Phrase-Silence:** \n")
            f.write("\n----------------------------------------------------------------\n\n")

    print(f"✅ Review file creado: {review_file_path} ({len(groups)} segments)")
    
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
    
    input("Presiona 'Y' para continuar…")



# ============== TTS Functions: Edge TTS Only with Debug Logging ==============
async def robust_synthesize_phrase(
    phrase: str,
    output_path: str,
    voice: str = "es-MX-DaliaNeural",  # Mexican Spanish voice
    rate: str = "+0%",
    max_retries: int = 3
):
    """
    Synthesize speech using Google TTS (gTTS) as fallback.
    """
    try:
        print(f"[Debug] Synthesizing phrase with Google TTS: '{phrase[:30]}…'")
        
        # Use Google TTS for Spanish
        tts = gTTS(text=phrase, lang='es', slow=False)
        tts.save(output_path)
        
        print(f"[Debug] Phrase synthesized successfully to {output_path}")
        return
        
    except Exception as e:
        print(f"[Error] Google TTS failed for phrase: '{phrase[:30]}…'. Exception: {e}")
        raise RuntimeError(f"Failed to synthesize phrase: {phrase[:30]}…")

async def synthesize_phrase_edge_hybrid(
    phrase: str,
    output_path: str,
    voice: str = "es-MX-DaliaNeural",  # Mexican Spanish voice
    rate: str = "+0%"
):
    # Para compatibilidad, redirigimos hacia robust_synthesize
    await robust_synthesize_phrase(phrase, output_path, voice, rate)


def merge_short_phrases(phrases, weights, min_chars=40, max_chars=None):
    new_ph, new_wt = [], []
    buf_ph, buf_wt = "", 0.0
    for ph, wt in zip(phrases, weights):
        if not buf_ph:
            buf_ph, buf_wt = ph, wt
        else:
            if len(buf_ph) < min_chars or len(ph) < min_chars:
                cand = buf_ph + " " + ph
                # si no hay max_chars definido, fusionamos sin condición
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


def parse_review_file(review_file_path):
    """
    Lee el review file y devuelve una lista de dicts con :
      - start_s, end_s, original, final_translation, voice_speed
      - pre_silence, post_silence, start_offset_ms, end_offset_ms
      - phrases (lista de frases) e inter_phrase_silences (lista de silencios internos)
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

        # valores por defecto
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

    print(f"✅ Parsed {len(segments)} segments desde el review file.")
    return segments


async def async_generate_translated_audio_with_sync_using_review(
    subtitle_source_path, output_audio_path,
    debug_log_path, review_file_path
):
    # 1) (Re)generación sistemática del review file
    generate_translation_review_file(
        subtitle_source_path,
        review_file_path,
        from_lang="en",
        to_lang="es",
        max_group_duration_secs=25.0
    )
    print("✅ Review file regenerado, piensa en reportar tus offsets personalizados si es necesario.")

    # 2) Lectura del review file enriquecido
    segments = parse_review_file(review_file_path)

    combined = AudioSegment.silent(duration=0)
    debug    = []

    for idx, seg in enumerate(segments):
        start_s = seg["start_s"]
        end_s   = seg["end_s"]
        total_ms = int((end_s - start_s) * 1000)

        # Recuperación de settings
        text    = seg["final_translation"]
        rate    = seg["voice_speed"]
        pre_ms  = int(seg["pre_silence"])
        post_ms = int(seg["post_silence"])
        soff    = seg["start_offset_ms"]
        eoff    = seg["end_offset_ms"]

        # Phrase splitting & TTS
        phrases = split_spanish_phrases(text)
        weights = calculate_phrase_weights(text, phrases)
        phrases, weights = merge_short_phrases(phrases, weights, min_chars=40)

        # Budget para la síntesis sola
        content_ms = max(0, total_ms - pre_ms - post_ms)

        # Síntesis frase por frase
        phrase_audios = []
        for i, ph in enumerate(phrases):
            dur_s   = (content_ms * weights[i]) / 1000.0
            tmp_mp3 = os.path.join(tempfile.gettempdir(), f"tmp_{idx}_{i}.mp3")
            await robust_synthesize_phrase(ph, tmp_mp3, rate=rate)
            aud = AudioSegment.from_mp3(tmp_mp3)
            os.remove(tmp_mp3)
            aud = adjust_audio_duration(aud, dur_s)
            phrase_audios.append(aud)

        # Inter-phrase silences
        n_inter = max(0, len(phrases) - 1)
        if seg.get("inter_phrase_silences"):
            inter_applied = seg["inter_phrase_silences"][:n_inter]
            inter_applied += [0] * (n_inter - len(inter_applied))
        else:
            available = content_ms - sum(a.duration_seconds * 1000 for a in phrase_audios)
            sil_ms = (available // n_inter) if (n_inter and available>0) else 0
            inter_applied = [sil_ms] * n_inter

        # Reconstrucción del segmento
        seg_audio = AudioSegment.silent(duration=pre_ms)
        for i, aud in enumerate(phrase_audios):
            seg_audio += aud
            if i < len(inter_applied):
                seg_audio += AudioSegment.silent(duration=inter_applied[i])
        seg_audio += AudioSegment.silent(duration=post_ms)

        # Offset de fin
        if eoff > 0:
            seg_audio += AudioSegment.silent(duration=eoff)
        elif eoff < 0:
            seg_audio = seg_audio[:eoff]

        # Medición del desplazamiento para debug
        nons2 = detect_nonsilent(seg_audio,
                                 min_silence_len=50,
                                 silence_thresh=seg_audio.dBFS - 16)
        start_a = nons2[0][0] if nons2 else pre_ms
        end_a   = nons2[-1][1] if nons2 else (len(seg_audio)-post_ms)
        abs_s_a = int(start_s * 1000) + start_a
        abs_e_a = int(start_s * 1000) + end_a
        abs_s_v = int(start_s * 1000) + soff
        abs_e_v = int(end_s   * 1000) + eoff
        decal_start = abs_s_a - abs_s_v
        decal_end   = abs_e_a - abs_e_v

        # Colocación en la timeline
        start_ms = int(start_s * 1000) + soff
        if len(combined) < start_ms:
            combined += AudioSegment.silent(duration=start_ms - len(combined))
        elif len(combined) > start_ms and soff < 0:
            combined = combined[:start_ms]
        combined += seg_audio

        # Registro para debug
        debug.append(
            f"Segment {idx+1} ({start_s:.2f}-{end_s:.2f}s): "
            f"pre={pre_ms}ms, post={post_ms}ms, speed={rate}, "
            f"inter={inter_applied}, "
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
    print("Generating Mexican Spanish audio with synchronization and manual overrides...")
    await async_generate_translated_audio_with_sync_using_review(subtitle_file_en, translated_audio, debug_log_file, review_file)
    print("Merging audio and video...")
    merge_audio_video()
    print(f"Process completed! Output video: {output_video}")

if __name__ == "__main__":
    asyncio.run(async_main())
