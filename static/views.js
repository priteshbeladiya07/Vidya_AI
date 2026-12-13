import katex from './vendor/katex.mjs';

const paths = {
  overview:'M3 10l9-7 9 7v10H3V10Zm6 10v-6h6v6', study:'M3 5c4-2 7-1 9 1 2-2 5-3 9-1v14c-4-2-7-1-9 1-2-2-5-3-9-1V5Zm9 1v14',
  library:'M4 4h4v16H4zm7 0h4v16h-4zm6 2 3-1 4 14-3 1z', understanding:'M3 19h18M6 15v-4m6 4V5m6 10V8',
  revisit:'M3 12a9 9 0 1 1 3 6.7M3 6v6h6m3-5v5l3 2', settings:'M11 4h2l1 3 2 1 3-.5 1 2-2 2v2l2 2-1 2-3-.5-2 1-1 3h-2l-1-3-2-1-3 .5-1-2 2-2v-2l-2-2 1-2 3 .5 2-1 1-3ZM12 10a2 2 0 1 0 0 4 2 2 0 0 0 0-4Z',
  file:'M5 3h9l5 5v13H5V3Zm9 0v6h5M8 13h8m-8 4h6', menu:'M4 6h16M4 12h16M4 18h16',
  close:'m6 6 12 12M6 18 18 6', arrow:'M4 12h15m-6-6 6 6-6 6',
  mic:'M9 6a3 3 0 0 1 6 0v6a3 3 0 0 1-6 0V6Zm-3 6a6 6 0 0 0 12 0m-6 6v3m-3 0h6',
  upload:'M12 16V4m-5 5 5-5 5 5M4 15v5h16v-5',
};
export const icon = name => '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="' + paths[name] + '"/></svg>';
export const esc = (value = '') => String(value).replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
export const button = (label, action, style = 'outline', attrs = '') =>
  '<button type="button" class="button ' + style + '" data-action="' + action + '" ' + attrs + '>' + label + '</button>';
export const go = (label, page, style = 'outline') =>
  '<button type="button" class="button ' + style + '" data-go="' + page + '">' + label + '</button>';
const attr = (name, value) => 'data-' + name + '="' + esc(value) + '"';
export const brand = '<a href="#" data-go="home" class="brand" aria-label="Vidya AI home"><img class="brand-icon" width="40" height="40" src="/static/vidya-icon.png" alt=""><img class="brand-wordmark" width="105" height="33" src="/static/vidya-wordmark.png" alt=""></a>';
export const languageNames = {en:'English', hi:'हिन्दी', gu:'ગુજરાતી'};
const nav = {overview:'Overview', study:'Study room', library:'Library', understanding:'My understanding', revisit:'Revisit', settings:'Settings'};
const modes = {learn:'Learn', test:'Test yourself', chat:'Ask Vidya', revisit:'Revisit'};
const floors = ['Adaptive', 'Foundation', 'Intermediate', 'Advanced'];
const flags = {en:'en-IN', hi:'hi-IN', gu:'gu-IN'};
const dot = state => '<i aria-hidden="true" class="topic-dot ' + String(state || '').toLowerCase().replace(/ /g, '-') + '"></i>';
const date = value => new Intl.DateTimeFormat(undefined, {dateStyle:'medium'}).format(new Date(value));
const selected = (current, value) => current === value ? ' selected' : '';
const heading = (label, title, detail) =>
  '<header class="page-heading"><p class="kicker"><span class="kicker-line"></span>' + esc(label) + '</p><h1>' + esc(title) + '</h1><p>' + esc(detail) + '</p></header>';
const brandStamp = '<div class="doc-icon">' + icon('file') + '</div>';
const label = topic => topic.profile?.state || 'Not assessed';
const status = text => text ? '<div class="busy" role="status"><i class="spinner" aria-hidden="true"></i>' + esc(text) + '</div>' : '';
const notice = text => '<p class="note" role="status">' + esc(text) + '</p>';
const error = text => text ? '<p class="alert" role="alert">' + esc(text) + '</p>' : '';
function cite(refs = [], doc) {
  if (!refs.length) return '';
  const pages = new Map();
  for (const {page, quote} of refs) {
    if (!pages.has(page)) pages.set(page, new Set());
    if (quote) pages.get(page).add(quote);
  }
  const buttons = [...pages.keys()].sort((a, b) => a - b).map(page => {
    const quotes = [...pages.get(page)];
    return button(icon('file') + ' Page ' + esc(page), 'source', 'citation',
      [attr('doc', doc), attr('page', page), attr('quote', quotes[0] || ''), attr('quotes', JSON.stringify(quotes))].join(' '));
  });
  return '<div class="citations" role="group" aria-label="Cited pages"><span class="meta">Cited pages</span>' + buttons.join('') + '</div>';
}

export function prose(text) {
  const formula = (value, displayMode = false) => {
    try {
      if (value.length > 300) throw new Error('Expression exceeds rendering limit');
      return katex.renderToString(value, {displayMode, output:'mathml', trust:false, maxExpand:200, maxSize:8});
    } catch { return '<code>' + esc(value) + '</code>'; }
  };
  const inline = value => value.split(/(\x60[^\x60\n]+\x60|\$[^$\n]+\$)/g).map((token, index) => {
    if (index % 2) return token.startsWith('$') ? formula(token.slice(1, -1)) : '<code>' + esc(token.slice(1,-1)) + '</code>';
    return esc(token).replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>')
      .replace(/(?<!\*)\*([^*\n]+)\*/g, '<em>$1</em>');
  }).join('');
  return '<div class="prose">' + String(text || '').split(/\x60\x60\x60(?:[a-z]*\n)?/i).map((part, i) => {
    if (i % 2) return '<pre><code>' + esc(part.trim()) + '</code></pre>';
    return part.trim().split(/\n\s*\n/).filter(Boolean).map(paragraph => {
      if (paragraph.startsWith('$$') && paragraph.endsWith('$$')) return formula(paragraph.slice(2, -2), true);
      const blocks = [];
      for (const line of paragraph.split(/\r?\n/)) {
        const item = /^\s*(?:([-*+•])|(\d+)[.)])\s+(.+)$/.exec(line);
        const heading = /^#{1,6}\s+(.+)$/.exec(line.trim());
        const type = item ? (item[1] ? 'ul' : 'ol') : heading ? 'h3' : 'p';
        const last = blocks.at(-1);
        if (!item && !heading && /^\s+/.test(line) && ['ul','ol'].includes(last?.type)) {
          last.lines[last.lines.length - 1] += ' ' + line.trim();
        } else {
          const value = item?.[3] || heading?.[1] || line.trim();
          if (last?.type === type && type !== 'h3') last.lines.push(value);
          else blocks.push({type, lines:[value], start:Number(item?.[2])});
        }
      }
      return blocks.map(({type, lines, start}) => {
        if (type === 'ul' || type === 'ol') {
          const offset = type === 'ol' && start !== 1 ? ' start="' + start + '"' : '';
          return '<' + type + offset + '>' + lines.map(line => '<li>' + inline(line) + '</li>').join('') + '</' + type + '>';
        }
        return '<' + type + '>' + inline(lines.join(' ')) + '</' + type + '>';
      }).join('');
    }).join('');
  }).join('') + '</div>';
}

export function shell(s, doc) {
  const name = s.user?.name || 'Guest learner';
  const avatar = s.user ? Array.from(name)[0].toUpperCase() : 'V';
  const profileActions = s.user ? '<button type="button" data-action="logout">Sign out</button>' :
    '<a href="/login">Sign in</a><a href="/register">Register</a>';
  const navButton = page => '<button type="button" class="button quiet" data-go="' + page + '"' + (s.page === page ? ' aria-current="page"' : '') + '>' + icon(page) + nav[page] + '</button>';
  const sidebar = brand + '<nav aria-label="Study workspace">' + Object.keys(nav).slice(0, 5).map(navButton).join('') + '</nav>' +
    (doc ? '<div class="current"><p class="kicker">Current material</p>' + go(icon('file') + esc(doc.title), 'study', 'quiet') + '</div>' : '') +
    '<div class="sidebar-bottom"><div class="guest"><span class="avatar" aria-hidden="true">' + esc(avatar) + '</span>' + esc(name) + '</div>' +
    '<div class="profile-actions">' + profileActions + '</div>' + navButton('settings') + '</div>';
  const lang = Object.entries(languageNames).map(([code, name]) => '<option value="' + code + '"' + selected(s.prefs.language, code) + '>' + name + '</option>').join('');
  const top = '<div class="crumb"><button type="button" id="mobile-nav" class="icon-button" data-action="menu" aria-label="Workspace menu" aria-controls="sidebar" aria-expanded="' + s.menu + '">' + icon('menu') + '</button><a class="home-link" href="/" data-go="home"><span aria-hidden="true">←</span> Home</a><span aria-hidden="true">/</span><strong>' + esc(doc?.title || nav[s.page]) + '</strong></div>' +
    '<div class="top-actions"><select id="language" aria-label="Learning language">' + lang + '</select>' +
    (doc ? button(icon('file') + '<span class="source-label">View source</span>', 'source', 'outline', 'aria-label="View source"') : '') + '</div>';
  return {sidebar, top};
}

export function documentRow(doc, deletable = true, pending = false) {
  const coverage = doc.unreadable.length ? ' · ' + doc.unreadable.length + ' need review' : '';
  const indexState = pending ? 'Finding topics…' : doc.topics.length ? doc.topics.length + ' topics' : doc.unreadable.length === doc.pages ?
    'Awaiting transcription' : 'Ready for topic indexing';
  return '<li class="row" data-material="' + esc(doc.id) + '" data-title="' + esc(doc.title.toLowerCase()) + '"><div class="row-main">' + brandStamp + '<div><h3>' + esc(doc.title) + '</h3><p class="meta">' + doc.pages + (doc.pages === 1 ? ' page' : ' pages') + ' · ' + indexState + coverage + '</p></div></div><div class="actions">' +
    button('Open ' + icon('arrow'), 'open', 'outline', attr('doc', doc.id)) +
    (doc.topics.length ? revisionLink(doc.id) : '') +
    (deletable ? button('Delete', 'delete', 'quiet destructive', attr('doc', doc.id) + ' aria-label="Delete ' + esc(doc.title) + '"') : '') + '</div></li>';
}

function revisionLink(id) {
  return '<a class="button outline" href="/api/documents/' + encodeURIComponent(id) +
    '/revision-sheet">Revision sheet</a>';
}

function listTopics(topics, doc, action) {
  return '<ul class="rows">' + topics.map(t => '<li class="row"><div><strong>' + dot(label(t)) + ' ' + esc(t.name) + '</strong><p class="meta">' + esc(label(t)) + (t.profile?.due ? ' · ' + date(t.profile.due) + ' · ' + t.profile.interval + (t.profile.interval === 1 ? ' day' : ' days') : '') + '</p></div>' +
    button(action === 'revision' ? 'Start practice' : 'Practise topic', action, 'outline', attr('doc', doc.id) + ' ' + attr('topic', t.id)) + '</li>').join('') + '</ul>';
}

const sample = () => button('Try sample material', 'sample');

export function overview(s, doc) {
  const weak = s.documents.flatMap(d => d.topics.filter(t => label(t) === 'Weak').map(t => [d, t]));
  const due = s.documents.flatMap(d => d.topics.filter(t => t.profile?.due && new Date(t.profile.due) <= new Date()).map(t => [d, t]));
  const assessed = s.documents.flatMap(d => d.topics.filter(t => t.profile?.attempts));
  const last = s.attempts.slice(-4).reverse();
  const next = assessed.filter(t => t.profile?.due && new Date(t.profile.due) > new Date())
    .sort((a, b) => a.profile.due.localeCompare(b.profile.due))[0];
  return '<div class="overview-welcome">' + heading('Your study room', doc ? 'Welcome back to Vidya.' : 'Make yourself at home.', 'A little less memorizing. A little more understanding.') +
    '<img src="/static/study-images/campus-courtyard.webp" width="1080" height="720" alt=""></div>' +
    '<section class="panel"><h2>' + (doc ? 'Continue studying' : 'Start with something you want to understand.') + '</h2>' +
    (doc ? '<ul class="rows">' + documentRow(doc, false, s.indexing.has(doc.id)) + '</ul>' : '<p class="muted">Bring a PDF, a photo or your own notes. You can also explore an original sample on how plants use light.</p><div class="actions section">' + go('Add material', 'library', 'primary') + sample() + '</div>') + '</section>' +
    (doc ? '<div class="split section"><section class="panel"><h2>My understanding</h2><p>' + assessed.length + ' topics assessed · ' + weak.length + ' need attention</p><p class="meta">' + (due.length ? due.length + ' reviews due now' : 'No reviews due now') + '</p>' +
      (weak.length ? '<p class="meta">Needs attention · ' + esc(weak.slice(0, 3).map(([,t]) => t.name).join(', ')) + '</p>' : '') +
      (next ? '<p class="meta">Next review · ' + esc(next.name) + ' · ' + date(next.profile.due) + '</p>' : '') + '<div class="actions section">' + go('View progress', 'understanding') + go('Revision queue', 'revisit') + '</div></section><section class="panel"><h2>Recent activity</h2>' +
      (last.length ? '<ul class="rows">' + last.map(a => '<li class="row"><span>' + esc(s.documents.find(d => d.id === a.doc)?.topics.find(t => t.id === a.topic)?.name || 'Practice') + '</span><strong>' + a.score + '/10</strong></li>').join('') + '</ul>' : '<p class="muted">Your first assessed answer will appear here.</p>') + '</section></div>' : '');
}

export function library(s) {
  return heading('Your study material', 'The library.', 'Add a source, then open it in your study room.') +
    '<div class="split"><section class="panel"><h2>Add a file</h2><form class="stack" data-form="upload"><label class="field">File <input type="file" name="file" accept=".pdf,.txt,.jpg,.jpeg,.png"></label>' +
    '<p class="meta">PDF, UTF-8 TXT, JPG or PNG · Up to 12 MB</p><p>For handwritten notes, upload a clear photo or scanned PDF. Review the transcription before studying.</p><div class="actions"><button class="button primary">' + icon('upload') + ' Add to library</button></div></form></section>' +
    '<section class="panel"><h2>Paste notes</h2><form class="stack" data-form="notes"><label class="field">Title <input name="title" maxlength="120" value="' + esc(s.notesTitle) + '" placeholder="e.g. Forces and motion"></label>' +
    '<label class="field">Notes <textarea required name="notes" maxlength="500000" placeholder="Paste your study material here…">' + esc(s.notes) + '</textarea></label><div class="actions"><button class="button primary">Save notes</button></div></form></section></div>' +
    status(s.busy) + error(s.error) + '<section class="section"><div class="section-row"><h2>Your materials</h2><input type="search" id="library-search" aria-label="Search library" placeholder="Search materials"></div>' +
    '<ul class="rows">' + s.documents.map(doc => documentRow(doc, true, s.indexing.has(doc.id))).join('') + '</ul><p class="muted" id="library-empty"' + (s.documents.length ? ' hidden' : '') + '>No matching materials in your library.</p></section>' +
    '<div class="actions section">' + sample() + '<a class="button outline" href="/static/sample-materials/light-and-leaves.pdf" download>Download sample PDF</a></div>';
}

function rail(s, doc) {
  const count = doc.topics.filter(t => t.profile?.attempts).length;
  return '<aside class="rail" aria-label="Learning path"><p class="kicker"><span class="kicker-line"></span>Your learning path</p><h2>Concepts to explore</h2><p class="meta">' + count + ' of ' + doc.topics.length + ' assessed</p>' +
    '<progress aria-label="Topics assessed" value="' + count + '" max="' + Math.max(doc.topics.length, 1) + '"></progress><div class="rail-list">' + doc.topics.map(t => button(dot(label(t)) + '<span>' + esc(t.name) + '</span>', 'topic', 'topic-select', 'aria-pressed="' + (s.topic === t.id) + '" ' + attr('topic', t.id) + ' title="' + esc(label(t)) + '"')).join('') +
    '</div>' + (doc.topics.some(t => label(t) === 'Weak') ? '<div class="section">' + button('Practise my weak topics', 'weak', 'outline') + '</div>' : '') + '</aside>';
}

export function feedback(f, doc) {
  if (!f) return '';
  if (f.abstained) return '<section class="grade"><h3>Assessment on hold</h3>' + prose(f.explanation) + '</section>';
  const details = (title, items) => items?.length ? '<h3>' + title + '</h3><ul>' + items.map(item => '<li>' + esc(item) + '</li>').join('') + '</ul>' : '';
  return '<section class="grade" id="feedback" tabindex="-1"><p class="grade-value">' + f.score + '<small> / 10</small></p><p class="meta">' + esc(f.classification) + ' · ' + (f.assisted ? 'With hints' : 'Independent') + '</p>' +
    details('What you understood', f.understood) + details('What was missing', f.missing) + details('Contradictory reasoning', f.contradiction ? [f.contradiction] : []) +
    details('Outside the available source', f.outsideSource ? [f.outsideSource] : []) +
    (f.misconception ? '<h3>Possible misconception</h3>' + prose(f.misconception.reasoning) + '<p><strong>Review</strong> ' + esc(f.misconception.prerequisite) + '</p>' + prose(f.misconception.repair) + '<p><strong>Think it through</strong> ' + esc(f.misconception.followup) + '</p>' : '') +
    '<h3>Feedback</h3>' + prose(f.explanation) + cite(f.evidence, doc.id) + '<p class="muted">' + esc(f.nextStep) + '</p><div class="actions">' +
    button('Retest in a new scenario', 'question', 'primary', attr('practice', 'transfer')) + button('Review the concept', 'repair') +
    (f.mode === 'viva' ? go('Review session history', 'understanding') : '') + '</div></section>';
}

function test(s, doc, topic) {
  const q = s.question;
  if (!q || q.topic !== topic.id || q.language !== s.prefs.language) {
    return '<p class="kicker">' + esc(topic.name) + '</p><h2>Explain it in your own words.</h2><p class="muted">Try a conceptual question drawn from this material.</p><div class="actions">' +
      (q?.topic === topic.id ? button('Translate current question', 'translate', 'primary') : '') +
      button('Generate a question', 'question', q?.topic === topic.id ? 'outline' : 'primary', attr('practice', s.practice)) + button('Start viva' , 'question', 'outline', attr('practice', 'viva')) + '</div>';
  }
  const current = s.attempts.find(a => a.doc === doc.id && a.question === q.id);
  const n = s.attempts.filter(a => a.doc === doc.id).length + (current ? 0 : 1);
  return '<p class="kicker">' + esc(topic.name) + ' · Question ' + n + '</p><p class="tag">' + esc(q.difficulty) +
    (q.mode === 'transfer' ? ' · Transfer' : q.mode === 'viva' ? ' · Viva' : '') + '</p><h2 class="section" lang="' + q.language + '">' + esc(q.prompt) + '</h2>' +
    '<p class="meta">' + esc(q.kind) + ' · Answer in your own words</p>' +
    (current ? '' : '<form data-form="grade" class="stack section"><label class="field">Your answer<textarea required name="answer" maxlength="12000" lang="' +
    q.language + '" placeholder="Explain your reasoning here…">' + esc(s.draft) + '</textarea></label><div class="actions">' +
    '<button class="button primary">Submit answer ' + icon('arrow') + '</button>' +
    button(s.hint?.level >= 3 ? 'Show the explanation' : s.hint ? 'Next hint' : 'Get a hint', 'hint') +
    (s.prefs.speech ? button(icon('mic') + ' Dictate', 'mic', 'outline', 'aria-pressed="false"') : '') +
    '</div><p class="meta" role="status" id="speech-status"></p></form>') +
    (s.hint && !current ? '<div class="section note">' + esc(s.hint.hint) + cite(s.hint.evidence, doc.id) + '</div>' : '') +
    feedback(s.feedback || current, doc) + '<div class="actions">' + button('New question', 'question', 'quiet', attr('practice', q.mode)) + '</div>';
}

function learn(s, doc, topic) {
  const result = s.explanation;
  return '<p class="kicker">' + esc(s.style === 'repair' ? 'Targeted review' : 'From your material') + '</p><h2>' + esc(topic.name) + '</h2><p>' +
    esc(topic.description) + '</p>' + (result ? '<div class="section" lang="' + s.prefs.language + '">' + prose(result.answer) + '</div>' : '') +
    cite([...(topic.evidence || []), ...(result?.evidence || [])], doc.id) +
    '<div class="actions">' + button('Check my understanding ' + icon('arrow'), 'start-test', 'primary') + button(result ? 'Explain again' : 'Explain this concept', 'learn') + button('Ask a follow-up', 'ask', 'quiet') + revisionLink(doc.id) + '</div>';
}

function chat(s, doc) {
  return '<h2>Ask Vidya.</h2><div class="chat">' +
    (s.chat.length ? s.chat.map(c => '<article><p class="chat-user">' + esc(c.user) + '</p>' + prose(c.answer) + cite(c.evidence, doc.id) + '</article>').join('') :
     '<p class="muted">Ask about a passage, get a hint, or explain a concept and see what questions come back.</p>') + '</div>' +
    '<form data-form="chat" class="stack"><label class="field">Tutor mode<select id="chat-style"><option value="chat"' + selected(s.chatStyle, 'chat') + '>Ask a question</option><option value="socratic"' + selected(s.chatStyle, 'socratic') + '>Socratic hints</option><option value="teachback"' + selected(s.chatStyle, 'teachback') + '>TeachBack</option></select></label>' +
    '<label class="field">Your message<textarea required name="message" maxlength="5000" placeholder="What would you like to understand?">' + esc(s.message) + '</textarea></label><div class="actions"><button class="button primary">Send ' + icon('arrow') + '</button>' +
    (s.prefs.speech ? button(icon('mic') + ' Dictate', 'mic', 'outline', 'aria-pressed="false"') : '') +
    (s.busy ? button('Stop waiting', 'cancel', 'quiet') : '') + '</div><p class="meta" id="speech-status" role="status"></p></form>';
}

function preview(doc) {
  if (!doc.preview?.length) return '';
  return '<section class="source-preview section" aria-label="Source preview"><p class="kicker">From your pages</p>' +
    doc.preview.map(({page, quote, more}) => '<div>' +
      button(icon('file') + ' Page ' + page, 'source', 'citation', attr('page', page) + ' ' + attr('quote', quote)) +
      '<p dir="auto">' + esc(quote) + (more ? '…' : '') + '</p></div>').join('') + '</section>';
}

export function study(s, doc, topic) {
  let content = '';
  const indexing = s.indexing?.has(doc?.id);
  const scanReview = doc?.unreadable?.length && !s.question ?
    '<div class="section note"><p>Review the scanned pages before practice. Only saved transcriptions and readable pages are included.</p>' +
    '<div class="actions">' + button('Review page ' + doc.unreadable[0], 'source', 'outline', attr('page', doc.unreadable[0])) +
    '<span>' + doc.unreadable.length + ' to review</span></div></div>' : '';
  if (!doc) content = '<section class="panel"><h2>Your study room is ready.</h2><p class="muted">Choose a material to see its topics and begin practice.</p><div class="actions section">' + go('Open library', 'library', 'primary') + sample() + '</div></section>';
  else if (!topic) content = '<section class="panel"><h2>' + esc(doc.title) + '</h2><p class="muted">' + (doc.pages - doc.unreadable.length) + ' of ' + doc.pages + ' pages ready to study.</p>' +
    scanReview + '<div class="actions section">' +
    (indexing ? status('Finding topics and checking citations. You can read or open another document.') :
      doc.pages > doc.unreadable.length ? button((doc.unreadable.length ? 'Use readable pages' : 'Find topics') + ' ' + icon('arrow'), 'index', 'primary') : '') +
    button('View source', 'source') + '</div>' + status(s.busy) + error(s.error || s.indexErrors?.get(doc.id)) + preview(doc) + '</section>';
  else {
    const body = {learn: () => learn(s, doc, topic), test: () => test(s, doc, topic), chat: () => chat(s, doc), revisit: () => reviews(s, doc)}[s.mode]();
    content = scanReview + '<div class="workspace-grid"><section class="canvas" aria-label="Learning canvas"><nav class="tabs" aria-label="Study modes">' +
      Object.entries(modes).map(([mode, title]) => '<button type="button" data-action="mode" ' + attr('mode', mode) + (s.mode === mode ? ' aria-current="page"' : '') + '>' + title + '</button>').join('') +
      '</nav><div class="canvas-content">' + body + status(s.busy) + error(s.error) + '</div></section>' + rail(s, doc) + '</div>';
  }
  return heading('Your study room', 'Make it make sense.', 'Read closely, test an idea, or ask a question. Your source is always within reach.') +
    (doc && !s.modelReady ? '<div class="section-row">' + notice('You can read your material now. AI study actions require a model configured by the workspace host.') + '</div>' : '') + content;
}

export function reviews(s, active = null) {
  const docs = active ? [active] : s.documents;
  const groups = [
    ['Overdue', (t, now) => t.profile?.due && new Date(t.profile.due) < new Date(now.getFullYear(), now.getMonth(), now.getDate())],
    ['Due today', (t, now) => t.profile?.due && new Date(t.profile.due).toDateString() === now.toDateString()],

    ['Upcoming', (t, now) => t.profile?.due && new Date(t.profile.due) >= new Date(now.getFullYear(), now.getMonth(), now.getDate()+1)],
  ];
  const now = new Date();
  return groups.map(([name, include]) => {
    const rows = docs.map(d => listTopics(d.topics.filter(t => include(t, now)), d, 'revision')).filter(list => list !== '<ul class="rows"></ul>').join('');
    return '<div class="section"><h3>' + name + '</h3>' + (rows || '<p class="muted">No reviews in this queue.</p>') + '</div>';
  }).join('') + '<div class="section"><h3>Review history</h3>' +
    history(s.attempts.filter(a => a.mode === 'revision' && (!active || a.doc === active.id)), s.documents) + '</div>';
}

function history(attempts, docs) {
  return attempts.length ? '<ul class="rows">' + attempts.slice(-9).reverse().map(a => '<li class="row"><div><strong>' +
    esc(docs.find(d => d.id === a.doc)?.topics.find(t => t.id === a.topic)?.name || 'Study attempt') + '</strong><p class="meta">' + date(a.date) + ' · ' +
    esc(a.difficulty) + ' · ' + (a.assisted ? 'With hints' : 'Independent') + '</p></div><strong>' + a.score + '/10</strong></li>').join('') +
    '</ul>' : '<p class="muted">There are no completed attempts here yet.</p>';
}

export function understanding(s, doc, topic) {
  const weak = doc?.topics.filter(t => label(t) === 'Weak') || [];
  const related = doc?.topics.filter(t => topic && t.id !== topic.id && t.evidence.some(r => topic.evidence.some(e => e.id === r.id))) || [];
  const local = s.attempts.filter(a => a.doc === doc?.id && a.topic === topic?.id);
  return heading('My understanding', 'See what you understand.', 'Explore assessed concepts, observed gaps and your recent practice.') +
    (doc?.topics.length ? '<section class="panel"><div class="section-row"><h2>Knowledge map</h2>' + (weak.length ? button('Practise my weak topics', 'weak', 'primary') : '') +
    '</div><p class="meta">' + esc(doc.title) + ' · Select a concept to inspect its evidence.</p><div class="map" aria-label="Concepts">' +
    doc.topics.map(t => button(dot(label(t)) + esc(t.name), 'topic', 'outline', attr('topic', t.id) + ' aria-pressed="' + (topic?.id === t.id) + '" aria-label="' + esc(t.name + ', ' + label(t)) + '"')).join('') +
    '</div>' + (topic ? '<h3>' + esc(topic.name) + '</h3><p>' + esc(topic.description) + '</p><p class="meta">' + esc(label(topic)) + (topic.profile?.score != null ? ' · ' + topic.profile.score + '/10 independent estimate' : '') + '</p>' +
    cite(topic.evidence, doc.id) + (related.length ?
        '<div class="map-links"><p class="meta">Shared source passages</p><ul class="concept-links">' + related.map(t =>
          '<li>' + button(dot(label(t)) + esc(t.name), 'topic', 'outline', attr('topic', t.id)) + '</li>').join('') + '</ul></div>' : '') +
    (topic.recurring?.length ? '<p class="note">Recurring pattern · ' + esc(topic.recurring.join(' · ')) + '</p>' : '') +
    '<div class="actions section">' + button('Practise concept', 'practice', 'primary', attr('doc', doc.id) + ' ' + attr('topic', topic.id)) + go('Learn concept', 'study') + '</div><div class="section"><h3>Concept history</h3>' + history(local, s.documents) + '</div>' : '') + '</section>' :
     '<section class="panel"><h2>Start with your first concept.</h2>' + go('Open library', 'library', 'primary') + '</section>') +
    '<section class="panel section"><h2>Assessment history</h2>' + history(s.attempts, s.documents) + '</section>';
}

export const revisit = s => heading('Your revision queue', 'Revisit what matters.', 'Return to a concept when its review is due.') + '<section class="panel">' + reviews(s) + '</section>';

export function settings(s) {
  return heading('Your preferences', 'Make it yours.', 'Set your learning pace, language and input preferences.') +
    (s.user ? '<p class="account-details">Signed in as <strong>' + esc(s.user.email) + '</strong></p>' : '') +
    '<section class="panel"><form data-form="preferences" class="stack"><label class="field">Difficulty<select name="difficulty">' +
    floors.map(level => '<option' + selected(s.prefs.difficulty, level) + '>' + level + '</option>').join('') + '</select></label>' +
    '<label><input name="speech" type="checkbox"' + (s.prefs.speech ? ' checked' : '') + '> Show microphone controls</label><div class="actions"><button class="button primary">Save preferences</button></div></form></section>' +
    '<section class="panel section"><h2>Data and privacy</h2><p>Vidya stores your material and learning activity in your workspace. Relevant passages and messages are sent to the configured AI provider when you request AI help. Independent fallback providers may be used during interruptions.</p>' +
    '<p>Dictation may use your browser’s speech service. If you choose Record with Groq, Vidya sends a new recording to Groq for transcription. Vidya does not save the audio. Draft with vision sends the selected page image for transcription.</p>' +
    '<p class="muted">Deleting a document removes its source passages, learned topics, conversations, and recorded attempts. ' +
    (s.user ? 'Clearing the workspace removes learning data and preferences. You keep your account.' : 'Deleting your workspace removes all learning data and preferences.') +
    '</p><div class="actions section">' + go('Manage documents', 'library') + button(s.user ? 'Clear workspace' : 'Delete workspace', 'reset', 'outline destructive') + '</div></section>';
}

export function region(s) {
  const doc = s.documents.find(d => d.id === s.doc);
  const topic = doc?.topics.find(t => t.id === s.topic);
  return {doc, topic};
}

export const speechLocale = language => flags[language];

function pdfParagraphs(text) {
  const paragraphs = [];
  let lines = [];
  function finish() {
    if (lines.length) paragraphs.push(lines.join(' '));
    lines = [];
  }
  for (const raw of text.split(/\r\n?|\n/)) {
    const line = raw.trim();
    if (!line) { finish(); continue; }
    const previous = lines.at(-1) || '';
    const shortTitle = !paragraphs.length && lines.length === 1 &&
      previous.length < 60 && !/[.!?।,:;]$/.test(previous) && /^\p{Lu}/u.test(line);
    if (shortTitle || /[.!?।॥。！？]["”’)»]?$/.test(previous) || /^(?:[-•▪]|\d+[.)])\s/.test(line)) finish();
    lines.push(line);
  }
  finish();
  return paragraphs;
}

export function sourceText(original, quotes = [], method = '', isSample = false) {
  const pdf = method === 'pdf';
  const blocks = pdf ? pdfParagraphs(original) : [original];
  const text = blocks.join('\n\n');
  const ranges = [];
  for (const quote of Array.isArray(quotes) ? quotes : [quotes]) {
    if (!quote?.trim()) continue;
    const pattern = quote.trim().split(/\s+/u).map(token =>
      token.replace(/[.*+?^$(){}|[\]\\]/g, '\\$&')).join('\\s+');
    const match = new RegExp(pattern, 'u').exec(text);
    if (match) ranges.push([match.index, match.index + match[0].length]);
  }
  ranges.sort((a, b) => a[0] - b[0]);
  let offset = 0;
  return blocks.map((block, index) => {
    const end = offset + block.length;
    let cursor = offset;
    let html = '';
    for (const [start, stop] of ranges) {
      if (stop <= cursor || start >= end) continue;
      const from = Math.max(start, cursor);
      const to = Math.min(stop, end);
      html += esc(text.slice(cursor, from)) + '<mark>' + esc(text.slice(from, to)) + '</mark>';
      cursor = to;
    }
    html += esc(text.slice(cursor, end));
    offset = end + 2;
    if (pdf && isSample && index === blocks.length - 1 && /^VIDYA AI\s*\//.test(block)) {
      return '<footer class="source-imprint"><img src="/static/vidya-icon.png" width="24" height="24" alt=""><strong>' + html + '</strong></footer>';
    }
    return pdf ? '<p>' + html + '</p>' : html;
  }).join('');
}
