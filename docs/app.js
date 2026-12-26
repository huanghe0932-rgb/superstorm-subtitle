'use strict';

const $ = id => document.getElementById(id);
const sample = [
  {name: 'harbor.zh.lrc', text: '[ti:港口散步]\n[00:00.500]拐过钟楼，就到老码头了。\n[00:00.500]拐过钟楼，就到老码头了。\n[00:04.000]看右边，蓝色的小船刚刚靠岸。\n[00:07.250]沿着白线走，我们在灯塔下碰面。\n[00:11.000]'},
  {name: 'harbor.en.srt', text: '1\n00:00:00,500 --> 00:00:04,200\nTurn at the clock tower to reach the old pier.\n\n2\n00:00:04,000 --> 00:00:07,250\nOn the right, a blue boat has just docked.\n\n3\n00:00:07,250 --> 00:00:11,000\nFollow the white line. Meet me at the lighthouse.'}
];
const errors = {
  format: ['请只添加 .lrc 或 .srt 文件。', 'Choose .lrc or .srt files only.'],
  encoding: ['无法解码，请另存为 UTF-8 后再试。', 'Cannot decode. Try saving as UTF-8.'],
  timing: ['时间请填整数。总时长和末句停留必须大于零。', 'Use integer milliseconds and positive durations.'],
  empty: ['未找到有效字幕，请检查时间标签。', 'No readable cues. Check time tags.'],
  invisible: ['没有可见字幕，请调整偏移或总时长。', 'No visible cues. Check shift and duration.'],
  big: ['浏览器版支持最多 20 个文件，合计 5 MB。', 'Max 20 files and 5 MB total.'],
  complex: ['字幕行或时间标签过多，请分段处理。', 'Too many lines or time tags. Split the input into parts.'],
  read: ['无法读取文件，请重新选择。', 'Cannot read the file. Select it again.']
};
const controls = ['shift', 'duration', 'tail'].map($);
let english = new URLSearchParams(location.search).get('lang') === 'en';
let files = [...sample], demo = true, generation = 0, cues = [], shown = 0;
let frame = 0, active = -1;
const t = (zh, en) => english ? en : zh;
const node = (tag, text) => {
  const element = document.createElement(tag);
  element.textContent = text;
  return element;
};
const clock = ms => Subtitles.stamp(ms).split(',')[0].replace(/^00:/, '');

function language() {
  document.documentElement.lang = t('zh-CN', 'en');
  $('otherTool').href = 'transcript.html' + t('', '?lang=en');
  $('language').textContent = t('English', '中文');
  document.querySelectorAll('[data-en]').forEach(el => {
    el.dataset.zh ??= el.textContent;
    el.textContent = t(el.dataset.zh, el.dataset.en);
  });
  refresh();
}

function button(text, label, action) {
  const btn = node('button', text);
  btn.title = label;
  btn.setAttribute('aria-label', label);
  btn.addEventListener('click', action);
  return btn;
}

function listFiles() {
  $('files').replaceChildren();
  $('fileInfo').textContent = demo ? t('示例文件 · 导入后自动替换', 'Demo · importing replaces these') :
    t('排在前面的文件显示在上行', 'First file appears on top');
  $('prompt').textContent = demo || !files.length ? t('点击或拖入字幕文件', 'Choose or drop subtitle files') :
    t('继续添加文件', 'Add more files');
  $('clear').disabled = !files.length;
  files.forEach((file, i) => {
    const row = node('div', '');
    row.className = 'file';
    row.append(node('b', String(i + 1).padStart(2, '0')), node('span', file.name));
    if (i > 0) row.append(button('↑', t('上移 ', 'Move up ') + file.name, () => {
      [files[i], files[i - 1]] = [files[i - 1], files[i]];
      refresh();
    }));
    row.append(button('×', t('移除 ', 'Remove ') + file.name, () => {
      files.splice(i, 1);
      if (!files.length) demo = false;
      refresh();
    }));
    $('files').append(row);
  });
}

async function importFiles(selection) {
  if (!selection.length) return;
  const ticket = ++generation;
  const pending = [...selection];
  const existing = demo ? [] : files;
  $('download').disabled = true;
  try {
    if (pending.some(file => !/\.(lrc|srt)$/i.test(file.name))) throw Error('format');
    const all = [...existing, ...pending];
    if (all.length > 20 || all.reduce((size, file) => size + file.size, 0) > 5000000) throw Error('big');
    const imported = await Promise.all(pending.map(async file => ({
      name: file.name, size: file.size, text: Subtitles.decode(new Uint8Array(await file.arrayBuffer()))
    })));
    if (ticket !== generation) return;
    files = [...existing, ...imported];
    demo = false;
    refresh();
  } catch (error) {
    if (ticket === generation) {
      $('problem').textContent = t(...(errors[error.message] ?? errors.read)) +
        t(' 本次导入未生效，请重新选择。', ' Import canceled. Choose files again.');
    }
  }
}

function showMore() {
  const limit = Math.min(shown + 100, cues.length);
  for (; shown < limit; shown++) {
    const i = shown, cue = cues[i];
    const item = node('button', '');
    item.append(node('time', Subtitles.stamp(cue.start) + ' → ' + Subtitles.stamp(cue.end)),
      node('span', cue.text));
    item.addEventListener('click', () => { stop(); seek(cue.start); });
    item.classList.toggle('active', active === i);
    $('cues').append(item);
  }
  $('more').hidden = shown >= cues.length;
}

function seek(ms) {
  $('seek').value = ms;
  $('clock').textContent = clock(ms) + ' / ' + clock(cues.length ? +$('seek').max : 0);
  let lo = 0, hi = cues.length;
  while (lo < hi) {
    const i = (lo + hi) >> 1;
    if (cues[i].end > ms) hi = i;
    else lo = i + 1;
  }
  const current = cues[lo]?.start <= ms ? lo : -1;
  if (current === active) return;
  $('cues').children[active]?.classList.remove('active');
  active = current;
  $('cues').children[active]?.classList.add('active');
  $('caption').textContent = cues[active]?.text ?? '';
}

function stop() {
  cancelAnimationFrame(frame);
  frame = 0;
  $('play').setAttribute('aria-label', t('播放字幕', 'Play subtitles'));
  $('state').setAttribute('d', 'M3 1v14l11-7z');
}

function togglePlayback() {
  if (frame) { stop(); return; }
  const end = +$('seek').max;
  const origin = performance.now() - (+$('seek').value >= end ? 0 : +$('seek').value);
  $('play').setAttribute('aria-label', t('暂停', 'Pause'));
  $('state').setAttribute('d', 'M3 1h4v14H3zM9 1h4v14H9z');
  function tick(time) {
    const ms = Math.min(end, Math.max(0, Math.round(time - origin)));
    seek(ms);
    if (ms >= end) stop();
    else frame = requestAnimationFrame(tick);
  }
  frame = requestAnimationFrame(tick);
}

function refresh() {
  generation++;
  stop();
  listFiles();
  $('problem').textContent = '';
  $('warnings').hidden = true;
  $('context').textContent = demo ? t('示例  /  港口散步', 'DEMO  /  HARBOR WALK') :
    t('本地预览', 'LOCAL PREVIEW');
  $('cues').replaceChildren();
  $('cues').scrollTop = 0;
  $('download').disabled = $('play').disabled = $('seek').disabled = true;
  $('more').hidden = true;
  $('stats').textContent = t('等待可用字幕', 'Waiting for subtitles');
  $('caption').textContent = t('导入字幕或载入示例', 'Import subtitles or load the demo');
  cues = [];
  active = -1;
  shown = 0;
  seek(0);
  if (!files.length) return;
  try {
    if (controls.some(el => !el.validity.valid)) throw Error('timing');
    const result = Subtitles.convert(files, +$('shift').value, +$('duration').value || null, +$('tail').value);
    cues = result.cues;
    const {duplicates: d, overlaps: o, warnings: w} = result;
    $('stats').textContent = t(cues.length + ' 条字幕  ·  去重 ' + d + ' 行  ·  修剪 ' + o + ' 处重叠',
      cues.length + ' cue' + (cues.length === 1 ? '' : 's') + '  ·  ' +
      d + ' duplicate' + (d === 1 ? '' : 's') + '  ·  ' + o + ' overlap' + (o === 1 ? '' : 's'));
    if (w.length) {
      $('warnings').hidden = false;
      $('warnings').firstElementChild.textContent = t('请检查格式异常的行，部分内容可能被跳过', 'Check malformed lines. Some text may be skipped.') + ' (' + w.length + ')';
      $('warnings').lastElementChild.textContent = w.slice(0, 50).join('\n') + (w.length > 50 ? '\n…' : '');
    }
    $('download').disabled = $('play').disabled = $('seek').disabled = false;
    $('seek').max = cues[cues.length - 1].end;
    showMore();
    seek(cues[0].start);
  } catch (error) {
    $('problem').textContent = (error.file ? error.file + ' · ' : '') + t(...(errors[error.message] ?? errors.read));
    $('caption').textContent = t('请检查文件和时间设置', 'Check files and timing');
  }
}

function reset() {
  controls.forEach(el => { el.value = el.defaultValue; });
  refresh();
}

$('language').onclick = () => { english = !english; language(); };
$('demo').onclick = () => { files = [...sample]; demo = true; reset(); };
$('clear').onclick = () => { files = []; demo = false; reset(); };
$('reset').onclick = reset;
$('drop').onclick = () => $('pick').click();
$('pick').onchange = event => { importFiles(event.target.files); event.target.value = ''; };
window.ondragover = event => event.preventDefault();
window.ondrop = event => { event.preventDefault(); importFiles(event.dataTransfer.files); };
$('drop').ondragover = () => $('drop').classList.add('hover');
$('drop').ondragleave = $('drop').ondrop = () => $('drop').classList.remove('hover');
controls.forEach(el => { el.addEventListener('input', refresh); });
$('more').onclick = showMore;
$('play').onclick = togglePlayback;
$('seek').oninput = () => { stop(); seek(+$('seek').value); };
$('download').onclick = () => {
  const url = URL.createObjectURL(new Blob([Subtitles.render(cues)], {type: 'text/plain;charset=utf-8'}));
  const link = document.createElement('a');
  link.href = url;
  link.download = demo ? 'harbor.dual.srt' : 'superstorm.cleaned.srt';
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
};
language();
