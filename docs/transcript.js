'use strict';

const demoText = [
  '1', '00:00:00,500 --> 00:00:04,000',
  '拐过钟楼，就到老码头了。', 'Turn at the clock tower to reach the old pier.', '',
  '2', '00:00:04,000 --> 00:00:07,250',
  '看右边，蓝色的小船刚刚靠岸。', 'On the right, a blue boat has just docked.', '',
  '3', '00:00:07,250 --> 00:00:11,000',
  '沿着白线走，我们在灯塔下碰面。', 'Follow the white line. Meet me at the lighthouse.'
].join('\n');
const $ = id => document.getElementById(id);
const modes = [...document.querySelectorAll('[data-mode]')];
let english = new URLSearchParams(location.search).get('lang') === 'en';
const t = (zh, en) => english ? en : zh;
const errors = {
  empty: ['未识别到有效字幕，请检查时间码或切换格式。', 'No valid cues. Check timecodes or switch formats.'],
  complex: ['内容过大或时间标签过多，请分段处理。', 'Too much text or too many time tags. Split the input into parts.'],
  negative: ['LRC 偏移产生了负时间，请检查 offset 后再试。', 'The LRC offset produces negative times. Check the offset tag.'],
  format: ['请打开一个 5 MB 以内的 SRT 或 LRC 文件。', 'Open one SRT or LRC file up to 5 MB.'],
  read: ['无法读取，请将文件另存为 UTF-8 后再试。', 'Unable to read this file. Try saving a copy as UTF-8.']
};
let mode = 'all', filename = '', source = 'demo', error = '', revision = 0;
let txt = '', timed = '', pending;

function invalidate() {
  clearTimeout(pending);
  txt = timed = $('out').value = $('msg').textContent = $('stats').textContent = '';
  $('warn').hidden = true;
  $('warn').textContent = '';
  $('copy').disabled = $('srt').disabled = $('txt').disabled = true;
}

function notice(message) {
  $('warn').textContent = message;
  $('warn').hidden = !message;
}

function render() {
  invalidate();
  $('filename').textContent = {
    demo: t('示例 · harbor.dual.srt', 'Example · harbor.dual.srt'),
    edit: t('已编辑 · 本地字幕', 'Edited locally'),
    empty: t('等待导入或粘贴', 'Open a file or paste text'),
    file: filename
  }[source];
  for (const item of modes) item.setAttribute('aria-pressed', String(item.dataset.mode === mode));
  if (error) { notice(t(...errors[error])); return; }
  const input = $('src').value;
  if (!input.trim()) return;
  try {
    const {format, cues, text, warnings, irregular} = Subtitles.extract(input, $('fmt').value, mode);
    const notes = [];
    if (warnings.length) {
      const lines = warnings.slice(0, 8).join(', ') + (warnings.length > 8 ? '…' : '');
      notes.push(t('原文格式异常，可能漏句。请核对第 ' + lines + ' 行附近的内容。',
        'Some text may be skipped. Check formatting near source lines ' + lines + '.'));
    }
    if (irregular.length) {
      const ids = irregular.slice(0, 12).join(', ') + (irregular.length > 12 ? '…' : '');
      notes.push(t('有 ' + irregular.length + ' 段不符合双行格式，已完整保留。请检查第 ' + ids + ' 段。',
        'Kept all lines in ' + irregular.length + ' irregular cue(s). Review ' + ids + '.'));
    }
    notice(notes.join(' '));
    txt = text;
    timed = Subtitles.render(cues);
    $('out').value = $('timeline').checked ? timed : txt;
    $('out').classList.toggle('timed', $('timeline').checked);
    let count = 0;
    for (const ch of txt) if (!/\s/.test(ch)) count++;
    $('stats').textContent = format.toUpperCase() + ' · ' + cues.length + t(' 段', cues.length === 1 ? ' cue' : ' cues')
      + ' · ' + count + t(' 个非空字符', ' non-space characters');
    $('copy').disabled = !$('out').value.trim();
    $('txt').disabled = !txt.trim();
    $('srt').disabled = false;
  } catch (e) {
    notice(t(...(errors[e.message] ?? errors.read)));
  }
}

function language() {
  document.documentElement.lang = t('zh-CN', 'en');
  document.title = t('字幕转文稿 · SRT / LRC 转 TXT', 'Extract transcript · SRT / LRC to TXT') + ' · Superstorm Subtitle';
  $('language').textContent = t('English', '中文');
  $('otherTool').href = 'index.html' + t('', '?lang=en');
  for (const el of document.querySelectorAll('[data-en]')) {
    el.dataset.zh ??= el.textContent;
    el.textContent = t(el.dataset.zh, el.dataset.en);
  }
  $('src').placeholder = t('粘贴字幕，或把文件拖到这里', 'Paste subtitles or drop a file here');
  $('out').placeholder = t('提取结果会显示在这里', 'Your transcript will appear here');
  render();
}

function reset(kind) {
  revision++;
  filename = error = '';
  source = kind;
  mode = 'all';
  $('fmt').value = 'auto';
  $('timeline').checked = false;
  $('src').value = kind === 'demo' ? demoText : '';
  render();
}

async function load(files) {
  if (!files.length) return;
  const ticket = ++revision;
  invalidate();
  const file = files[0];
  if (files.length !== 1 || file.size > 5242880 || !/\.(srt|lrc)$/i.test(file.name)) {
    error = 'format';
    render();
    return;
  }
  try {
    const bytes = new Uint8Array(await file.arrayBuffer());
    if (ticket !== revision) return;
    const text = Subtitles.decode(bytes);
    reset('file');
    filename = file.name;
    $('src').value = text;
  } catch {
    if (ticket !== revision) return;
    error = 'read';
  }
  render();
}

function save(ext) {
  const base = source === 'demo' ? 'harbor' : filename.replace(/\.(srt|lrc)$/i, '') || 'subtitles';
  const data = ext === 'txt' ? txt.replace(/\n/g, '\r\n') : timed;
  const link = document.createElement('a');
  link.href = URL.createObjectURL(new Blob([data], {type: 'text/plain;charset=utf-8'}));
  link.download = base + '-' + mode + '.' + ext;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(link.href), 15000);
}

$('language').onclick = () => { english = !english; language(); };
for (const item of modes) item.onclick = () => { mode = item.dataset.mode; render(); };
$('src').onpaste = () => {
  // The first paste replaces the demo unless the user selected part of it to edit.
  const src = $('src');
  if (source === 'demo' && src.selectionStart === src.selectionEnd) src.select();
};
$('src').oninput = () => {
  revision++;
  invalidate();
  error = '';
  source = $('src').value ? 'edit' : 'empty';
  pending = setTimeout(render, 100);
};
$('fmt').onchange = $('timeline').onchange = render;
$('demo').onclick = () => reset('demo');
$('clear').onclick = () => { reset('empty'); $('src').focus(); };
$('pick').onclick = () => $('file').click();
$('file').onchange = () => { load([...$('file').files]); $('file').value = ''; };
document.ondragover = e => { if (e.dataTransfer.types.includes('Files')) e.preventDefault(); };
document.ondrop = e => {
  $('source').classList.remove('drag');
  if (e.dataTransfer.files.length) { e.preventDefault(); load(e.dataTransfer.files); }
};
$('source').ondragover = e => {
  if (e.dataTransfer.types.includes('Files')) $('source').classList.add('drag');
};
$('source').ondragleave = () => $('source').classList.remove('drag');
$('copy').onclick = async () => {
  try {
    await navigator.clipboard.writeText($('out').value);
    $('msg').textContent = t('已复制预览文字。', 'Preview copied.');
  } catch {
    $('out').focus();
    $('out').select();
    $('msg').textContent = t('已选中文字，请使用系统复制功能。', 'Text selected. Use your device’s copy command.');
  }
};
$('txt').onclick = () => save('txt');
$('srt').onclick = () => save('srt');
language();
reset('demo');
