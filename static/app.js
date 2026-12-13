import {recordForTranscription} from './voice.js';
import {button, documentRow, esc, icon, library, overview, region, revisit, settings, shell, sourceText, speechLocale, study, understanding} from './views.js';

const pages = {overview, library, study, understanding, revisit, settings};
const defaults = {language:'en', difficulty:'Adaptive', speech:true};
const landing = document.querySelector('#landing');
const app = document.querySelector('#application');
const main = document.querySelector('#workspace-main');
const drawer = document.querySelector('#source-drawer');
const sidebar = document.querySelector('#sidebar');
const confirmDialog = document.querySelector('#confirm-dialog');
const toast = document.querySelector('#toast');
let captured = {};
try { captured = JSON.parse(sessionStorage.getItem('vidya-study') || '{}'); } catch {}
const state = {
  page:'home', docsLoaded:false, user:null, scope:null, documents:[], attempts:[], doc:captured.doc, topic:captured.topic,
  prefs:defaults, modelReady:false, visionReady:false, mode:captured.mode || 'learn', practice:'practice',
  question:null, feedback:null, hint:null, explanation:null, chat:[], style:'learn', menu:false, busy:'', error:'',
  draft:captured.draft || '', draftFor:captured.draftFor || '', message:captured.message || '',
  chatStyle:'chat', notesTitle:'', notes:'', indexing:new Set(), indexErrors:new Map(),
};
let keys = captured.keys || {};
let speech = null;
let toastTimer;
let requestController;
let sourceTarget;
let sourceVersion = 0;
let lastFocus;
let pendingFile;
let preferencesChain = Promise.resolve();

function save() {
  if (!state.scope) return;
  try {
    sessionStorage.setItem('vidya-study', JSON.stringify({
      scope:state.scope,
      doc:state.doc, topic:state.topic, mode:state.mode, draft:state.draft, draftFor:state.draftFor,
      message:state.message, keys,
    }));
  } catch {}
}

async function api(path, {method = 'GET', body, signal} = {}) {
  let response;
  const headers = {};
  if (state.scope) headers['X-Vidya-Scope'] = state.scope;
  const raw = body instanceof FormData || body instanceof Blob;
  if (!raw && body !== undefined) headers['Content-Type'] = 'application/json';
  try {
    response = await fetch('/api/' + path, {
      method, signal, body:raw || body === undefined ? body : JSON.stringify(body),
      headers,
    });
  } catch (cause) {
    if (cause.name === 'AbortError') throw cause;
    throw new Error('The connection was interrupted. Your draft is still available. Try again.');
  }
  const result = await response.json().catch(() => ({error:'Vidya could not read the server response.'}));
  if (response.status === 409 && result.scopeChanged) location.reload();
  if (!response.ok) throw new Error(result.error || 'Vidya could not complete that action.');
  return result;
}

function showToast(message) {
  clearTimeout(toastTimer);
  toast.textContent = message;
  toast.hidden = false;
  toastTimer = setTimeout(() => { toast.hidden = true; }, 5400);
}

function reopenHome() {
  history.replaceState(null, '', '/');
  location.reload();
}

function render(focus = false) {
  speech?.abort();
  const home = state.page === 'home';
  const returningHome = home && !app.hidden;
  landing.hidden = !home;
  app.hidden = home;
  document.querySelector('.skip').href = home ? '#main' : '#workspace-main';
  document.title = home ? 'Vidya AI · Your quiet study room' : 'Vidya AI · ' + {
    overview:'Overview', library:'Library', study:'Study room', understanding:'My understanding', revisit:'Revisit', settings:'Settings',
  }[state.page];
  if (home) {
    if (focus && returningHome) document.querySelector('#hero-title').focus({preventScroll:true});
    return;
  }
  const {doc, topic} = region(state);
  const layout = shell(state, doc);
  sidebar.innerHTML = layout.sidebar;
  sidebar.classList.toggle('open', state.menu);
  document.querySelector('#app-top').innerHTML = layout.top;
  if (!state.docsLoaded) {
    main.innerHTML = '<p role="status" class="muted">Opening your workspace…</p>';
    document.querySelector('#language').disabled = true;
  } else main.innerHTML = pages[state.page](state, doc, topic);
  if (state.busy) {
    main.querySelectorAll('button[data-action],button[type=submit],form button:not([type])').forEach(control => {
      if (!['cancel','source'].includes(control.dataset.action)) control.disabled = true;
    });
  }
  if (focus) main.focus();
}

async function refresh() {
  const info = await api('workspace');
  if (!state.docsLoaded && captured.scope !== info.scope && (captured.scope || info.user)) {
    Object.assign(state, {doc:null, topic:null, mode:'learn', message:'', draft:'', draftFor:''});
    keys = {};
  }
  state.scope = info.scope;
  state.user = info.user;
  for (const link of landing.querySelectorAll('.account-link')) link.hidden = !!info.user;
  Object.assign(state, {documents:info.documents, attempts:info.attempts, modelReady:info.modelReady,
    visionReady:info.visionReady, speechReady:info.speechReady, prefs:info.preferences, docsLoaded:true});
  if (!info.documents.some(doc => doc.id === state.doc)) state.doc = info.documents[0]?.id;
  const {doc, topic} = region(state);
  if (!topic) state.topic = doc?.topics[0]?.id;
  for (const material of state.documents) {
    if (material.indexing) void findTopics(material.id, true);
  }
  save();
}

async function loadHistory(doc) {
  if (!doc) return;
  const result = await api('documents/' + doc + '/history');
  if (state.doc !== doc) return;
  state.chat = result.chat;
  state.question = result.question;
  if (state.draftFor !== state.question?.id) {
    state.draft = '';
    state.draftFor = state.question?.id;
  }
  save();
}

function navigate(page, internal = false) {
  if (page !== 'home' && !Object.hasOwn(pages, page)) return;
  state.page = page;
  state.menu = false;
  state.error = '';
  if (!internal) {
    history.pushState(null, '', page === 'home' ? location.pathname : '#' + page);
    window.scrollTo(0, 0);
  }
  render(true);
}

async function run(task, description, {cancel = false} = {}) {
  if (state.busy) return;
  const controller = cancel ? new AbortController() : null;
  requestController = controller;
  state.error = '';
  state.busy = description;
  render();
  try {
    await task(controller?.signal);
  } catch (failure) {
    if (failure.name === 'AbortError') showToast('Stopped waiting. Send again to recover the same request.');
    else {
      state.error = failure.message;
      if (state.page === 'home' || !['study','library'].includes(state.page)) showToast(failure.message);
    }
  } finally {
    state.busy = '';
    requestController = null;
    render();
  }
}

async function operation(kind, content, signal) {
  const doc = state.doc;
  const body = {language:state.prefs.language, ...content};
  const signature = JSON.stringify([doc, kind, body]);
  let key = keys[kind]?.signature === signature ? keys[kind].key : crypto.randomUUID();
  keys[kind] = {key, signature};
  save();
  const result = await api('documents/' + doc + '/do/' + kind, {method:'POST', body:{...body,key}, signal});
  if (keys[kind]?.key === key) delete keys[kind];
  save();
  return result;
}

async function openDoc(id, topicId, mode = 'learn', fresh = false) {
  const previous = state.doc;
  const doc = state.documents.find(d => d.id === id);
  if (!doc) return;
  state.doc = id;
  state.topic = topicId || doc.topics[0]?.id;
  state.mode = mode;
  state.feedback = state.hint = state.explanation = null;
  state.style = 'learn';
  if (previous !== id) {
    state.chat = [];
    state.question = null;
    state.draft = state.message = '';
    state.draftFor = '';
  }
  save();
  navigate('study');
  if (!fresh) await loadHistory(id);
}

async function findTopics(id, reconnect = false) {
  if (state.indexing.has(id)) return;
  state.indexing.add(id);
  state.indexErrors.delete(id);
  if (!state.busy && !reconnect) render();
  try {
    const path = 'documents/' + id + '/index';
    let result = await api(path, {method:reconnect ? 'GET' : 'POST'});
    while (result.pending) {
      await new Promise(resolve => setTimeout(resolve, 1500));
      if (!state.documents.some(item => item.id === id)) return;
      result = await api(path);
    }
    const {topics} = result;
    if (!topics?.length) throw new Error('Topic review stopped. Choose Find topics to resume.');
    const doc = state.documents.find(item => item.id === id);
    if (!doc) return;
    if (!doc.topics.length) doc.topics = topics;
    doc.preview = [];
    if (state.doc === id && !region(state).topic) {
      state.topic = doc.topics[0]?.id;
      save();
    }
  } catch (error) {
    state.indexErrors.set(id, error.message);
  } finally {
    state.indexing.delete(id);
    const doc = state.documents.find(item => item.id === id);
    if (doc && !state.busy) {
      if (state.doc === id && state.page === 'study') render();
      else {
        // Leave a search, pasted notes or another file selection undisturbed.
        const row = main.querySelector('[data-material="' + id + '"]');
        if (row) {
          const hidden = row.hidden;
          row.outerHTML = documentRow(doc, state.page === 'library');
          main.querySelector('[data-material="' + id + '"]').hidden = hidden;
        }
        showToast(doc.title + (doc.topics.length ? ' · Topics ready' : ' · Reopen to retry finding topics.'));
      }
    }
  }
}

function upload(form, {sample = false, revision = false} = {}) {
  return run(async () => {
    const {id, duplicate, material} = await api('documents', {method:'POST', body:form});
    if (revision) {
      location.assign('/api/documents/' + encodeURIComponent(id) + '/revision-sheet');
      return;
    }
    if (!sample) { state.notes = state.notesTitle = ''; pendingFile = null; }
    if (material && state.docsLoaded) {
      state.documents = [material, ...state.documents.filter(item => item.id !== id)];
    } else if (!state.documents.some(item => item.id === id && item.topics.length)) await refresh();
    await openDoc(id, null, 'learn', !duplicate);
    const doc = state.documents.find(item => item.id === id);
    if (duplicate) showToast('This material is already in your library.');
    if (!doc.topics.length && !doc.unreadable.length && state.modelReady && !duplicate) {
      void findTopics(id);
    }
  }, 'Extracting pages and preserving their source locations…');
}

async function sample({destination} = {}) {
  if (state.busy) return;
  if (!state.docsLoaded) {
    try { await initialWorkspace; } catch { return; }
  }
  const existing = state.documents.find(doc => doc.sample);
  if (existing && destination !== 'revision') return actions.open({doc:existing.id});
  const data = new FormData();
  data.set('sample', 'true');
  return upload(data, {sample:true, revision:destination === 'revision'});
}

function generate(practice = 'practice') {
  if (state.busy) return;
  state.mode = 'test';
  state.practice = practice;
  return run(async () => {
    const q = await operation('question', {topic:state.topic, mode:practice, difficulty:state.prefs.difficulty});
    state.question = q;
    state.draft = '';
    state.draftFor = q.id;
    state.hint = state.feedback = null;
    save();
  }, 'Writing a question and verifying its rubric…');
}

function explain(style = 'learn') {
  state.mode = 'learn';
  state.style = style;
  return run(async () => {
    state.explanation = await operation('learn', {topic:state.topic, style, again:!!state.explanation});
  }, 'Checking the relevant passages…');
}

function choosePractice(id, topic, mode) {
  return run(async () => {
    await openDoc(id, topic, 'test');
    state.practice = mode;
    const q = await operation('question', {topic:state.topic, mode, difficulty:state.prefs.difficulty});
    state.question = q;
    state.draft = '';
    state.draftFor = q.id;
    state.hint = state.feedback = null;
    save();
  }, 'Preparing a fresh practice question…');
}

function askConfirmation(title, message, callback) {
  confirmDialog.innerHTML = '<form method="dialog"><h2 id="confirm-title">' + esc(title) + '</h2><p>' +
    esc(message) + '</p><div class="actions"><button class="button outline" value="cancel" autofocus>Cancel</button>' +
    '<button class="button primary" value="confirm">Delete</button></div></form>';
  confirmDialog.returnValue = '';
  confirmDialog.addEventListener('close', () => {
    if (confirmDialog.returnValue === 'confirm') callback();
  }, {once:true});
  confirmDialog.showModal();
}

async function showSource(doc, page = 1, cited = {}) {
  if (!doc) return;
  const version = ++sourceVersion;
  sourceTarget = {doc, page, cited};
  const quotes = cited[page] || [];
  drawer.innerHTML = '<header class="drawer-head"><h2 id="source-title">Source evidence</h2>' +
    button(icon('close'), 'close-source', 'icon-button', 'aria-label="Close source" autofocus') + '</header><div class="drawer-content" id="drawer-content">Loading source…</div>';
  if (!drawer.open) {
    lastFocus = document.activeElement;
    drawer.showModal();
  } else drawer.querySelector('[autofocus]').focus();
  try {
    const entry = await api('documents/' + doc + '/source/' + page);
    if (version !== sourceVersion || !drawer.open) return;
    const editablePage = ['image','unreadable','reviewed'].includes(entry.method);
    const edit = editablePage && !(doc === state.doc && state.question);
    const isSample = state.documents.find(material => material.id === doc)?.sample === true;
    const options = Array.from({length:entry.count}, (_, i) => '<option value="' + (i + 1) + '"' +
      (i + 1 === page ? ' selected' : '') + '>Page ' + (i + 1) + '</option>').join('');
    drawer.querySelector('#drawer-content').innerHTML = '<p class="kicker">Page ' + entry.page + ' of ' + entry.count + '</p><h3>' + esc(entry.title) + '</h3><p class="meta">' +
      (entry.method === 'reviewed' ? 'Learner-reviewed transcription' : entry.text ? 'Original extracted text' : 'Needs review') +
      (quotes.length ? ' · Cited passage highlighted' : '') + '</p>' +
      (entry.count > 1 ? '<nav class="source-pages" aria-label="Document pages">' +
        button('←', 'set-page', 'outline', 'aria-label="Previous page" data-page="' + (page - 1) + '"' + (page <= 1 ? ' disabled' : '')) +
        '<label>Browse pages <select id="source-page">' + options + '</select></label>' +
        button('→', 'set-page', 'outline', 'aria-label="Next page" data-page="' + (page + 1) + '"' + (page >= entry.count ? ' disabled' : '')) + '</nav>' : '') +
      (entry.scanned ? '<img class="source-image section" src="/api/documents/' + encodeURIComponent(doc) + '/image/' + entry.page + '" alt="Original scanned page ' + entry.page + '">' : '') +
      (entry.text ? '<div class="source-text">' + sourceText(entry.text, quotes, entry.method, isSample) + '</div>' :
        '<p class="note section">' + (edit ? 'Review the text against the image before saving. Only saved text is used for study.' :
          'This page was excluded from practice. Add it as a separate image or paste its text in the library to study it.') + '</p>') +
      (edit ? '<form data-form="correction" class="stack section"><label class="field">Reviewed transcription<textarea required maxlength="18000" name="transcription">' + esc(entry.text) +
        '</textarea></label><div class="actions"><button class="button primary">Save transcription</button>' +
        (state.visionReady && entry.scanned ? button('Draft with vision', 'ocr') : '') + '</div><p class="meta" id="ocr-status" role="status"></p></form>' : '');
  } catch (failure) {
    if (version === sourceVersion && drawer.open) drawer.querySelector('#drawer-content').textContent = failure.message;
  }
}

function dictation({provider} = {}) {
  if (speech) {
    speech.stop();
    return;
  }
  const box = main.querySelector('textarea[name="answer"], textarea[name="message"]');
  if (!box) return;
  const status = main.querySelector('#speech-status');
  const control = main.querySelector('[data-action="mic"]');
  const submit = box.form.querySelector('button.primary');
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  const useGroq = provider === 'groq';
  let timer, recorder, received = false;
  const session = {
    stop() {
      control.disabled = true;
      status.textContent = 'Finishing your transcript…';
      if (!useGroq) timer = setTimeout(() => {
        finish('The browser speech service timed out. You can still type.', true);
        recorder.abort();
      }, 10000);
      recorder.stop();
    },
    abort() {
      clearTimeout(timer);
      speech = null;
      recorder?.abort();
    },
  };
  speech = session;
  submit.disabled = true;
  status.textContent = 'Waiting for the microphone…';
  control.textContent = 'Stop dictation';

  function listening() {
    if (speech !== session) return;
    control.setAttribute('aria-pressed', 'true');
    status.textContent = useGroq ? 'Recording for Groq. Stop to transcribe, or recording ends after two minutes.' :
      'Listening… Stop dictation when you finish speaking.';
  }
  function append(text) {
    if (speech !== session || !text || !box.isConnected) return;
    received = true;
    box.value = [box.value.trimEnd(), text].filter(Boolean).join(' ');
    box.dispatchEvent(new Event('input', {bubbles:true}));
  }
  function finish(message, offerAlternative = false) {
    if (speech !== session) return;
    clearTimeout(timer);
    speech = null;
    control.disabled = submit.disabled = false;
    control.setAttribute('aria-pressed', 'false');
    control.innerHTML = icon('mic') + ' Dictate';
    status.textContent = message || (received ? 'Review and edit the transcript before submitting.' : 'No speech detected. Try again or type.');
    if (!useGroq && (offerAlternative || !received) && state.speechReady &&
        navigator.mediaDevices?.getUserMedia && window.AudioWorkletNode) {
      status.insertAdjacentHTML('beforeend', ' ' + button('Record with Groq', 'mic', 'outline', 'data-provider="groq"') +
        ' This sends a new recording of up to two minutes to Groq for transcription.');
    }
  }
  if (useGroq) {
    recorder = recordForTranscription({
      onStart:listening, onError:finish,
      async onStop(audio) {
        if (speech !== session) return;
        control.disabled = true;
        status.textContent = 'Transcribing with Groq…';
        try {
          const result = await api('dictate', {method:'POST', body:audio});
          append(result.text);
          finish();
        } catch (error) { finish(error.message); }
      },
    });
    recorder.start();
    return;
  }
  if (!Recognition) {
    finish('Browser dictation is unavailable. You can still type.');
    return;
  }
  try {
    recorder = new Recognition();
    recorder.lang = speechLocale(state.prefs.language);
    recorder.continuous = true;
    recorder.interimResults = false;
    recorder.onstart = listening;
    recorder.onresult = event => {
      const text = Array.from(event.results).slice(event.resultIndex)
        .filter(result => result.isFinal).map(result => result[0].transcript.trim()).join(' ');
      append(text);
    };
    recorder.onerror = event => {
      const reasons = {
        'not-allowed':'Microphone access was denied. Allow it in your browser to dictate.',
        'audio-capture':'No microphone was detected.',
        'no-speech':'No speech was detected.',
        'network':'The speech service could not be reached.',
        'language-not-supported':'This browser cannot dictate in the selected language.',
      };
      finish((reasons[event.error] || 'Dictation was interrupted.') + ' You can still type.', true);
    };
    recorder.onend = () => finish();
    recorder.start();
  } catch { finish('Dictation could not start. You can still type.', true); }
}

window.addEventListener('pagehide', () => speech?.abort());

const actions = {
  async logout() {
    try {
      await api('auth/logout', {method:'POST', body:{}});
      try {
        sessionStorage.removeItem('vidya-study');
        localStorage.setItem('vidya-account-change', crypto.randomUUID());
      } catch {}
      reopenHome();
    } catch (failure) { showToast(failure.message); }
  },
  menu() {
    state.menu = !state.menu;
    render();
    (state.menu ? sidebar.querySelector('nav button') : document.querySelector('#mobile-nav'))?.focus();
  },
  sample,
  open: ({doc}) => run(() => openDoc(doc), 'Opening your material…'),
  delete: ({doc}) => {
    const entry = state.documents.find(d => d.id === doc);
    if (entry) askConfirmation('Delete ' + entry.title + '?', 'This deletes the source, questions, conversations and learning history for this material.', async () => {
      try {
        await api('documents/' + doc, {method:'DELETE'});
        if (state.doc === doc) {
          state.question = state.feedback = state.explanation = state.hint = null;
          state.chat = []; state.draft = state.message = ''; keys = {};
        }
        await refresh();
        await loadHistory(state.doc);
        render();
        showToast('Material deleted.');
      } catch (failure) { showToast(failure.message); }
    });
  },
  reset: () => askConfirmation(state.user ? 'Clear this workspace?' : 'Delete this workspace?', 'All your documents and learning activity in this workspace will be permanently removed.', async () => {
    try {
      await api('workspace', {method:'DELETE'});
      sessionStorage.removeItem('vidya-study');
      reopenHome();
    } catch (failure) { showToast(failure.message); }
  }),
  source: ({doc, page, quotes, quote}) => {
    const {topic} = region(state);
    const firstPage = Number(page || topic?.evidence[0]?.page || 1);
    return showSource(doc || state.doc, firstPage, {[firstPage]:quotes ? JSON.parse(quotes) : quote ? [quote] : []});
  },
  'close-source': () => drawer.close(),
  'set-page': ({page}) => showSource(sourceTarget.doc, Number(page), sourceTarget.cited),
  async ocr() {
    const status = drawer.querySelector('#ocr-status');
    const form = status.closest('form');
    const target = sourceTarget;
    status.textContent = 'Reading the scan…';
    const trigger = form.querySelector('[data-action="ocr"]');
    const field = form.elements.transcription;
    const submit = form.querySelector('button.primary');
    trigger.disabled = submit.disabled = field.readOnly = true;
    try {
      const result = await api('documents/' + target.doc + '/ocr/' + target.page, {method:'POST'});
      if (result.transcription.trim()) field.value = result.transcription;
      if (result.uncertain.length) status.textContent = 'Check these unclear parts: ' + result.uncertain.join(' · ');
      else if (!result.reliable || !result.transcription.trim()) status.textContent = 'This scan was hard to read. Correct the text using the image before saving.';
      else status.textContent = 'Check the draft against the image before saving.';
    } catch (failure) { status.textContent = failure.message; }
    finally { trigger.disabled = submit.disabled = field.readOnly = false; }
  },
  index: () => findTopics(state.doc),
  topic: ({topic}) => {
    state.topic = topic;
    state.explanation = state.hint = state.feedback = null;
    state.style = 'learn';
    state.error = '';
    save(); render();
    main.querySelector('[data-topic="' + topic + '"][aria-pressed="true"]')?.focus();
  },
  mode: ({mode}) => {
    state.mode = mode; state.error = '';
    render(); save();
    main.querySelector('[data-mode="' + mode + '"]')?.focus();
  },
  'start-test': () => generate('practice'),
  question: ({practice}) => generate(practice),
  translate: () => run(async () => {
    state.question = await api('documents/' + state.doc + '/question/' + state.question.id + '/translate', {method:'POST'});
    state.hint = null; save();
  }, 'Checking that the translated question keeps the same meaning…'),
  revision: ({doc, topic}) => choosePractice(doc, topic, 'revision'),
  practice: ({doc, topic}) => choosePractice(doc, topic, 'practice'),
  weak() {
    const {doc} = region(state);
    const topic = doc?.topics.filter(t => t.profile?.state === 'Weak').sort((a,b) => (a.profile.score ?? 0) - (b.profile.score ?? 0))[0];
    if (topic) return choosePractice(doc.id, topic.id, 'practice');
  },
  ask: () => { state.mode = 'chat'; save(); render(); main.querySelector('[name=message]')?.focus(); },
  learn: () => explain(state.style),
  repair: () => explain('repair'),
  hint: () => run(async () => {
    state.hint = await api('documents/' + state.doc + '/hint/' + state.question.id, {method:'POST'});
  }, 'Opening the next clue…'),
  mic: dictation,
  cancel: () => requestController?.abort(),
};

drawer.addEventListener('close', () => {
  sourceVersion += 1;
  if (lastFocus?.isConnected) lastFocus.focus();
  else document.querySelector('#app-top [data-action="source"]')?.focus();
});

document.addEventListener('click', event => {
  const control = event.target.closest('[data-go], [data-action]');
  if (!control || control.disabled) return;
  if (control.dataset.go) {
    event.preventDefault();
    if (state.busy) return;
    if (control.dataset.go === 'study') state.mode = 'learn';
    navigate(control.dataset.go);
    return;
  }
  const action = actions[control.dataset.action];
  if (action) {
    event.preventDefault();
    if (control.dataset.action === 'sample' && state.page === 'home') {
      const label = control.innerHTML;
      control.disabled = true;
      control.textContent = 'Opening…';
      action(control.dataset).finally(() => {
        control.innerHTML = label;
        control.disabled = false;
      });
      return;
    }
    action(control.dataset);
  }
});

function changePreferences(prefs) {
  preferencesChain = preferencesChain.catch(() => {}).then(async () => {
    try {
      const previous = state.prefs.language;
      state.prefs = await api('preferences', {method:'PUT', body:prefs});
      if (previous !== state.prefs.language) {
        state.explanation = state.hint = state.feedback = null;
        showToast('Learning language updated.');
      } else showToast('Preferences saved.');
      render();
      document.querySelector('#language')?.focus();
    } catch (failure) { showToast(failure.message); }
  });
}

document.addEventListener('change', event => {
  const target = event.target;
  if (target.id === 'source-page') return showSource(sourceTarget.doc, Number(target.value), sourceTarget.cited);
  if (target.id === 'language') {
    if (state.busy) { target.value = state.prefs.language; return; }
    changePreferences({...state.prefs, language:target.value});
  }
  if (target.id === 'chat-style') state.chatStyle = target.value;
  if (target.name === 'file') pendingFile = target.files[0];
});

document.addEventListener('input', event => {
  const target = event.target;
  if (target.name === 'answer') {
    state.draft = target.value; state.draftFor = state.question?.id; save();
  } else if (target.name === 'message') {
    state.message = target.value; save();
  } else if (target.name === 'title') state.notesTitle = target.value;
  else if (target.name === 'notes') state.notes = target.value;
  else if (target.id === 'library-search') {
    const query = target.value.trim().toLowerCase();
    const rows = main.querySelectorAll('[data-title]');
    rows.forEach(row => { row.hidden = !row.dataset.title.includes(query); });
    main.querySelector('#library-empty').hidden = Array.from(rows).some(row => !row.hidden);
  }
});

document.addEventListener('submit', async event => {
  const form = event.target;
  if (!form.dataset.form) return;
  event.preventDefault();
  const data = new FormData(form);
  switch (form.dataset.form) {
    case 'upload':
      if (!pendingFile) { showToast('Choose a file first.'); return; }
      data.set('file', pendingFile);
      return upload(data);
    case 'notes':
      return upload(data);
    case 'grade':
      if (speech) return;
      return run(async () => {
        state.feedback = await operation('grade', {question:state.question.id, answer:state.draft});
        if (!state.feedback.abstained) {
          state.draft = ''; save(); await refresh();
        }
        requestAnimationFrame(() => main.querySelector('#feedback')?.focus());
      }, 'Assessing your reasoning and checking the evidence…');
    case 'chat': {
      if (speech) return;
      const message = state.message;
      return run(async signal => {
        const reply = await operation('chat', {topic:state.topic, style:state.chatStyle, message}, signal);
        state.chat = [...state.chat, {user:message, ...reply}].slice(-20);
        if (state.message === message) state.message = '';
        save();
      }, 'Reading your material for a supported answer…', {cancel:true});
    }
    case 'preferences':
      return changePreferences({...state.prefs, difficulty:data.get('difficulty'), speech:data.has('speech')});
    case 'correction': {
      const status = form.querySelector('#ocr-status');
      const target = sourceTarget;
      try {
        const submit = form.querySelector('button:not([type])');
        submit.disabled = true;
        await api('documents/' + target.doc + '/source/' + target.page, {method:'PUT', body:{transcription:data.get('transcription')}});
        await refresh(); render(); drawer.close();
        showToast('Transcription saved. Find topics to include it in the study material.');
      } catch (failure) {
        status.textContent = failure.message;
        form.querySelector('button:not([type])').disabled = false;
      }
    }
  }
});

function fromHash() {
  const current = location.hash.slice(1);
  if (current === 'method' || current === 'main' || current === 'workspace-main') return;
  navigate(Object.hasOwn(pages, current) ? current : 'home', true);
}
window.addEventListener('popstate', fromHash);
window.addEventListener('storage', event => {
  if (event.key === 'vidya-account-change') location.reload();
});
window.addEventListener('pageshow', event => {
  if (event.persisted) location.reload();
});
window.addEventListener('hashchange', fromHash);
fromHash();
const initialWorkspace = refresh();
try {
  await initialWorkspace;
  await loadHistory(state.doc);
  render();
} catch (failure) {
  main.innerHTML = '<p role="alert">' + esc(failure.message) + '</p><button class="button outline" id="workspace-reload">Retry</button>';
  main.querySelector('#workspace-reload').addEventListener('click', () => location.reload());
  showToast(failure.message);
}
