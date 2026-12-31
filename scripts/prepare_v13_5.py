from pathlib import Path
import subprocess
import re
import sys

ROOTS = list(Path("source").rglob("app/src/main/assets/index.html"))
if len(ROOTS) != 1:
    raise SystemExit(f"Expected one app HTML file, found {len(ROOTS)}")
html_path = ROOTS[0]
root = html_path.parents[4]
video_source = Path("render/mama_musetalk.mp4")
if not video_source.exists():
    raise SystemExit("Neural MuseTalk MP4 missing in render/.")

video_dir = root / "app/src/main/assets/videos"
video_dir.mkdir(parents=True, exist_ok=True)
target_video = video_dir / "mama.mp4"
subprocess.run([
    "ffmpeg", "-y", "-i", str(video_source),
    "-vf", "scale=576:720:flags=lanczos,format=yuv420p",
    "-c:v", "libx264", "-preset", "medium", "-crf", "20",
    "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart",
    str(target_video)
], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

html = html_path.read_text(encoding="utf-8")
if "BUNDLED_WORD_VIDEOS" not in html:
    start = html.index("async function loadWordVideo(word){")
    end = html.index("\nasync function deleteWordVideo()", start)
    replacement = r"""
const BUNDLED_WORD_VIDEOS=Object.freeze({'мама':'videos/mama.mp4'});
function showBundledWordVideo(word,video,empty,note,token){
  const key=String(word||'').trim().toLowerCase();
  const src=BUNDLED_WORD_VIDEOS[key];
  if(!src||token!==videoLoadToken||!video||!video.isConnected)return false;
  video.src=src;video.hidden=false;video.load();
  if(empty)empty.hidden=true;
  const removeButton=document.getElementById('deleteWordVideoBtn');
  if(removeButton)removeButton.hidden=true;
  if(note)note.textContent='AI видеоклип за „'+word+'“. Натисни ▶ или „Кажи“, за да го гледаш и чуеш. След думата има пауза за повторение.';
  return true;
}
async function loadWordVideo(word){
  let token=++videoLoadToken,video=document.getElementById('wordVideo'),empty=document.getElementById('videoEmpty'),note=document.getElementById('videoNote');
  if(!video)return;
  if(currentVideoUrl){URL.revokeObjectURL(currentVideoUrl);currentVideoUrl=null;}
  video.pause();video.removeAttribute('src');video.load();video.hidden=true;
  if(empty)empty.hidden=false;
  let removeButton=document.getElementById('deleteWordVideoBtn');if(removeButton)removeButton.hidden=true;
  if(note)note.textContent='Проверявам за видеоклип към тази дума…';
  try{
    let db=await openVideoDB(),tx=db.transaction(VIDEO_STORE,'readonly'),req=tx.objectStore(VIDEO_STORE).get(word);
    req.onsuccess=()=>{
      let blob=req.result;db.close();
      if(token!==videoLoadToken||!video.isConnected)return;
      if(blob){
        currentVideoUrl=URL.createObjectURL(blob);video.src=currentVideoUrl;video.hidden=false;video.load();
        if(empty)empty.hidden=true;
        let btn=document.getElementById('deleteWordVideoBtn');if(btn)btn.hidden=false;
        if(note)note.textContent='Запис за „'+word+'“. Натисни ▶, за да го гледаш.';
        return;
      }
      if(!showBundledWordVideo(word,video,empty,note,token)&&note)note.textContent='Няма запис за тази дума. Родителят може да запише или избере видео.';
    };
    req.onerror=()=>{
      db.close();
      if(token===videoLoadToken&&!showBundledWordVideo(word,video,empty,note,token)&&note)note.textContent='Не успях да заредя видеоклипа.';
    };
  }catch(e){
    if(token===videoLoadToken&&!showBundledWordVideo(word,video,empty,note,token)&&note)note.textContent='Паметта за видеа не е достъпна. Можеш да използваш урока без видео.';
  }
}
"""
    html = html[:start] + replacement.strip() + html[end:]

old_say = "function sayCurrent(){if(current===null)return;say(data[current].items[idx][0]);}"
new_say = """function sayCurrent(){if(current===null)return;let word=data[current].items[idx][0],key=String(word||'').trim().toLowerCase(),video=document.getElementById('wordVideo');if(BUNDLED_WORD_VIDEOS[key]&&video&&!video.hidden&&video.src){try{video.pause();video.currentTime=0;let p=video.play();if(p&&p.catch)p.catch(()=>say(word));return;}catch(e){say(word);return;}}say(word);}"""
if old_say in html:
    html = html.replace(old_say, new_say, 1)
elif "BUNDLED_WORD_VIDEOS" in html and "video.play()" not in html:
    raise SystemExit("Video playback hook missing from sayCurrent().")

html = html.replace(
    "Натисни бутона и ме чуй как произнасям думата.",
    "Натисни бутона, за да чуеш и видиш как се произнася думата."
)
html = html.replace(
    "Видеоклипове не са включени предварително — добавяйте само записи с разрешение от родител/настойник.",
    "За „мама“ е включен AI демонстрационен видеоклип с български глас и пауза за повторение. За останалите думи родителят може да добавя разрешени клипове."
)
html_path.write_text(html, encoding="utf-8")


java_path = root / "app/src/main/java/bg/dumichki/app/MainActivity.java"
java_source = java_path.read_text(encoding="utf-8")
java_source = java_source.replace(
    "TextToSpeech.Engine.ACTION_TTS_SETTINGS",
    '"com.android.settings.TTS_SETTINGS"'
)
java_path.write_text(java_source, encoding="utf-8")

gradle_path = root / "app/build.gradle"
gradle = gradle_path.read_text(encoding="utf-8")
gradle = gradle.replace("versionCode 15", "versionCode 16")
gradle = gradle.replace("versionName '2.5'", "versionName '2.6'")
gradle_path.write_text(gradle, encoding="utf-8")

test_path = root / "scripts/test-project.js"
test = test_path.read_text(encoding="utf-8")
test = test.replace("versionCode 15", "versionCode 16")
test = test.replace("versionName '2.5'", "versionName '2.6'")
test = test.replace("версия 2.5 / versionCode 15", "версия 2.6 / versionCode 16")
marker = "assert(html.includes('storeWordVideoForWord(blob,word)'), 'Записът не се свързва със съответната дума.');"
if "'мама':'videos/mama.mp4'" not in test:
    if marker not in test:
        raise SystemExit("Test insertion marker missing.")
    test = test.replace(
        marker,
        marker + "\nassert(html.includes(\"'мама':'videos/mama.mp4'\"), 'Липсва вграденият AI клип за мама.');\nassert(html.includes('video.play()'), 'Бутонът Кажи не стартира видеото.');"
    )
test_path.write_text(test, encoding="utf-8")

(root / "README_BG.txt").write_text("""ДУМИЧКИ BG — ПРОЕКТ V13.5
Android версия: 2.6 / versionCode 16

НОВО ВЪВ V13.5
- Вграден е AI lip-sync видеоклип към думата „мама“.
- При натискане на „Кажи“ видеото възпроизвежда думата с български аудио запис.
- След произнасянето има 2,5 секунди тишина за повторение на детето.
- Родителски видеозапис, ако има такъв за същата дума, има приоритет над вградения клип.
- За останалите 154 думи е запазен Android TTS и възможността родителят да добавя видеоклипове.

ВАЖНО
Аватарът е синтетичен AI образ, не реално заснето дете. Гласът е синтезиран с отворения модел Glas BG bgmtts3-fast (woman2); гласовият модел/примерите са CC BY 4.0, Python пакетът е MIT. Посочване: Glas BG / BRAIN++ и авторите на модела.
MuseTalk проектът е MIT. MuseTalk синхронизира главно устата и областта на лицето; няма цялостна естествена анимация на тялото.

ЗАПАЗЕНА ФУНКЦИОНАЛНОСТ
- 9 категории и 155 думи.
- Android TTS и опит за повторение с микрофон.
- Запис на видео и звук до 15 секунди.
- Избор, преглед и изтриване на локален клип.
- Локално съхранение чрез IndexedDB.

ОГРАНИЧЕНИЯ
- Вграден е само демонстрационен клип за „мама“, не 155 видеа.
- Клипът е нискорезолюционен изход на общностната MuseTalk среда, увеличен за екрана на телефона.
- Не е извършен физически тест на Motorola Edge 60 Pro.

За тестове: node scripts/test-project.js
APK: app/build/outputs/apk/debug/app-debug.apk
""", encoding="utf-8")

report = """ДУМИЧКИ BG — ТЕХНИЧЕСКИ ОТЧЕТ V13.5
Android versionName 2.6 / versionCode 16

НОВО
1. Вграден AI lip-sync клип за „мама“: app/src/main/assets/videos/mama.mp4.
2. Бутонът „Кажи“ стартира вграденото видео и оригиналния звук.
3. След произнасянето на думата има 2,5 секунди пауза за повторение.
4. Родителски видеозапис за същата дума има приоритет над вградения клип.
5. За останалите думи е запазен Android TTS и възможността за локално добавяне на видеа.

ГЛАС И ЛИЦЕНЗ
Глас: Glas BG bgmtts3-fast, woman2. Гласовият модел и примерите са CC BY 4.0; Python пакетът е MIT. Посочване: Glas BG / BRAIN++ и авторите на модела.
MuseTalk: MIT.
Аватарът е синтетичен AI образ, не реално дете.

ОГРАНИЧЕНИЯ
- Само една демонстрационна дума е с вграден клип: „мама“.
- Останалите 154 думи използват наличния Android TTS, освен ако родител добави видео.
- MuseTalk синхронизира основно устата и част от лицевата област; няма цялостни телесни движения и жестове.
- Изходът е 288×360 px, мащабиран до 576×720 px за показване.
- Няма физически тест на Motorola Edge 60 Pro.
"""
(root / "BUILD_REPORT_V13_5.txt").write_text(report, encoding="utf-8")
old_report = root / "BUILD_REPORT_V13_4.txt"
if old_report.exists():
    old_report.unlink()
(video_dir / "README_BG.txt").write_text("""ВГРАДЕНО ВИДЕО ЗА ДУМАТА „МАМА“
Файл: mama.mp4
AI синтетичен аватар + синтезиран български глас Glas BG bgmtts3-fast woman2.
Има 2,5 секунди тишина след думата за повторение от детето.
Гласовият модел и примерите са CC BY 4.0; посочване: Glas BG / BRAIN++ и авторите на модела.
MuseTalk е MIT.
""", encoding="utf-8")

print("PROJECT_ROOT", root)
print("VIDEO_BYTES", target_video.stat().st_size)
print(subprocess.run(
    ["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=width,height",
     "-of", "json", str(target_video)],
    capture_output=True, text=True, check=True
).stdout)
