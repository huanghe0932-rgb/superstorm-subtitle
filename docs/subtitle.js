// Browser counterpart of superstorm_subtitle.py. All times are integer milliseconds.
'use strict';
const Subtitles = (() => {
  const ms = (h, m, s, f = '') => ((+h * 60 + +m) * 60 + +s) * 1000 + +f.padEnd(3, '0');
  const pad = n => String(n).padStart(2, '0');
  const stamp = t => pad(Math.floor(t / 3600000)) + ':' + pad(Math.floor(t / 60000) % 60)
    + ':' + pad(Math.floor(t / 1000) % 60) + ',' + String(t % 1000).padStart(3, '0');
  const sorted = values => [...values].sort((a, b) => a - b);
  const time = /(\d{1,6}):([0-5]\d):([0-5]\d)[,.](\d{1,3})/.source;
  const range = new RegExp('^' + time + '\\s*-->\\s*' + time + '(?:\\s+.*)?$');
  const tag = /\[(\d{1,6}):([0-5]\d)(?:[.,:](\d{1,3}))?\]/y;

  function decode(bytes) {
    let codecs = ['utf-8', 'gb18030'];
    if (bytes[0] === 255 && bytes[1] === 254) codecs = ['utf-16le'];
    else if (bytes[0] === 254 && bytes[1] === 255) codecs = ['utf-16be'];
    else if (bytes.includes(0)) {
      let balance = 0;
      bytes.forEach((b, i) => { if (!b) balance += i % 2 ? 1 : -1; });
      codecs = ['utf-16le', 'utf-16be'];
      if (balance < 0) codecs.reverse();
    }
    for (const codec of codecs) {
      try {
        const text = new TextDecoder(codec, {fatal: true}).decode(bytes);
        if (!text.includes('\0')) return text;
      } catch { /* Try the next encoding. */ }
    }
    throw Error('encoding');
  }

  function lrc(lines, tail, warn, budget) {
    const points = [];
    let offset = 0;
    lines.forEach((line, i) => {
      if (!line || /^\[(?:ar|ti|al|by|re|ve|length|au|id|la):.*\]$/i.test(line)) return;
      const shift = line.match(/^\[offset:\s*([+-]?\d{1,10})\s*\]$/i);
      if (shift) { offset = Number(shift[1]); return; }
      const times = [];
      let pos = 0, match;
      tag.lastIndex = 0;
      while ((match = tag.exec(line))) {
        if (--budget.tags < 0) throw Error('complex');
        times.push(ms(0, ...match.slice(1)));
        pos = tag.lastIndex;
      }
      if (!times.length) warn(i);
      const text = line.slice(pos).trim();
      // Repeated LRC time tags can turn a tiny file into a huge export.
      budget.chars -= text.length * times.length;
      if (budget.chars < 0) throw Error('complex');
      for (const start of times) points.push({start, text});
    });
    const starts = sorted(new Set(points.map(p => p.start)));
    const endAt = new Map(starts.map((t, i) => [t, starts[i + 1] ?? t + tail]));
    return points.filter(p => p.text).map(p => ({
      start: p.start + offset, end: endAt.get(p.start) + offset, text: p.text
    }));
  }

  function srt(lines, warn) {
    const cues = [];
    let index = 0;
    while (index < lines.length) {
      if (!lines[index]) { index++; continue; }
      if (/^\d+$/.test(lines[index]) && index + 1 < lines.length) index++;
      const row = index;
      const match = lines[index++].match(range);
      if (!match) { warn(row); continue; }
      const start = ms(...match.slice(1, 5)), end = ms(...match.slice(5));
      const words = [];
      while (lines[index]) {
        if (range.test(lines[index]) || (words.length && /^\d+$/.test(lines[index]) && range.test(lines[index + 1]))) {
          warn(index);
          break;
        }
        words.push(lines[index++]);
      }
      if (end <= start || !words.length) warn(row);
      else cues.push({start, end, text: words.join('\n')});
    }
    return cues;
  }

  // Extraction keeps source order, repeated cues and overlapping SRT intervals intact.
  function extract(input, format = 'auto', mode = 'all') {
    if (input.length > 5242880) throw Error('complex');
    const lines = input.split(/\r\n|[\r\n\u2028\u2029]/, 120001);
    if (lines.length > 120000) throw Error('complex');
    for (let i = 0; i < lines.length; i++) lines[i] = lines[i].trim();
    if (format === 'auto') format = lines.some(line => range.test(line)) ? 'srt' : 'lrc';
    const warnings = [], irregular = [];
    const warn = i => warnings.push(i + 1);
    const cues = format === 'lrc' ? lrc(lines, 3000, warn, {tags: 30000, chars: 3000000})
      : srt(lines, warn);
    if (!cues.length) throw Error('empty');
    if (cues.length > 30000) throw Error('complex');
    if (cues.some(c => c.start < 0)) throw Error('negative');
    if (mode !== 'all') {
      cues.forEach((cue, i) => {
        const parts = cue.text.split('\n');
        if (parts.length === 2) cue.text = parts[mode === 'first' ? 0 : 1];
        else irregular.push(i + 1);
      });
    }
    const text = cues.map(cue => cue.text
      .replace(/<\/?(?:b|i|u|s|font)(?:\s[^<>\n]*)?>/gi, '')
      .replace(/\{\\[^{}\n]*\}/g, '')).join('\n');
    return {cues, format, text, warnings, irregular};
  }

  function convert(files, shift = 0, duration = null, tail = 3000) {
    if (![shift, tail, duration ?? 1].every(n => Number.isInteger(n) && Math.abs(n) < 1e13)
        || tail <= 0 || (duration !== null && duration <= 0)) throw Error('timing');
    const groups = new Map(), warnings = [];
    const budget = {tags: 100000, chars: 10000000};
    let duplicates = 0, overlaps = 0;
    for (const file of files) {
      if (!/\.(srt|lrc)$/i.test(file.name)) throw Error('format');
      const warn = i => warnings.push(file.name + ' · ' + (i + 1));
      const lines = file.text.split(/\r\n|[\r\n\u2028\u2029]/, 300001);
      if (lines.length > 300000) throw Error('complex');
      for (let i = 0; i < lines.length; i++) lines[i] = lines[i].trim();
      const cues = /\.lrc$/i.test(file.name) ? lrc(lines, tail, warn, budget) : srt(lines, warn);
      if (!cues.length) throw Object.assign(Error('empty'), {file: file.name});
      for (const cue of cues) {
        const start = cue.start + shift, end = cue.end + shift;
        const group = groups.get(start) ?? {end, lines: new Set()};
        group.end = Math.max(group.end, end);
        for (const line of cue.text.split('\n')) {
          if (group.lines.has(line)) duplicates++;
          group.lines.add(line);
        }
        groups.set(start, group);
      }
    }
    const cues = [], starts = sorted(groups.keys());
    starts.forEach((start, index) => {
      let {end, lines} = groups.get(start);
      if (end > starts[index + 1]) { end = starts[index + 1]; overlaps++; }
      if (duration !== null) end = Math.min(end, duration);
      start = Math.max(0, start);
      if (end > start) cues.push({start, end, text: [...lines].join('\n')});
    });
    if (!cues.length) throw Error('invisible');
    return {cues, warnings, duplicates, overlaps};
  }

  function render(cues) {
    return cues.map(({start, end, text}, i) =>
      [i + 1, stamp(start) + ' --> ' + stamp(end), text, ''].join('\n')
    ).join('\n').replace(/\n/g, '\r\n');
  }

  return {convert, extract, render, stamp, decode};
})();
