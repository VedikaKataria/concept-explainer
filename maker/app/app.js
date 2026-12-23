// The three maker screens: My lessons, New lesson and Progress.
// Text is always added with textContent, never as HTML, so nothing typed or written by the model can run.

const STEP_NAMES = {
  transcribe: 'Write down what is said',
  stills: 'Save pictures of the slides or board',
  notes: 'Read the notes',
  sources: 'Join everything into one record',
  ideas: 'Find the ideas',
  choose: 'Choose which to teach',
  write: 'Write the lesson',
  check: 'Check it against the lecture',
}
const STATE_NAMES = { waiting: 'Waiting', running: 'Working', done: 'Done', failed: 'Stopped' }

const screen = document.getElementById('screen')
const message = document.getElementById('message')
let timer = null
let lastShown = ''

// el('p', { className: 'hint' }, 'text', otherElement)
function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props)
  node.append(...children.filter((c) => c !== null && c !== undefined && c !== false))
  return node
}

function showError(text) {
  message.textContent = text
  message.hidden = !text
}

async function api(method, path, body, isFile = false) {
  let response
  try {
    response = await fetch('/api/' + path, {
      method,
      headers: { 'X-Concept-Maker': '1' },
      body: isFile ? body : body && JSON.stringify(body),
    })
  } catch {
    throw new Error('The app is not answering. Is it still running in the terminal?')
  }
  const data = await response.json()
  if (!response.ok) throw new Error(data.error)
  return data
}

function button(text, action, className = '') {
  const b = el('button', { type: 'button', className }, text)
  b.onclick = async () => {
    b.disabled = true
    showError('')
    try {
      await action()
    } catch (e) {
      showError(e.message)
    }
    b.disabled = false
  }
  return b
}

// --- My lessons ---

function summary(l) {
  if (l.question) return 'Waiting for your answer'
  if (l.active) return 'Being made'
  if (!l.finished) return l.steps.length ? 'Stopped before the end' : 'Not started'
  if (l.notPublishable.length) return 'Finished, but not ready to publish'
  return l.onSite ? 'Checked, and copied to the public site' : 'Checked and ready to publish'
}

function deleteControls(l) {
  const box = el('span', { className: 'actions' })
  const ask = button('Delete', async () => {
    box.replaceChildren(
      el('span', {}, 'Delete this lesson, its uploaded video and notes, and all its work files?'),
      button('Yes, delete everything', async () => {
        await api('DELETE', `lectures/${l.id}`)
        if (location.hash === '#lessons') await showLessons()
        else location.hash = '#lessons'
      }),
      button('Keep it', async () => box.replaceChildren(ask)),
    )
  })
  box.append(ask)
  return box
}

async function showLessons() {
  const lectures = await api('GET', 'lectures')
  screen.replaceChildren(
    el('h1', { className: 'home-title' }, 'My lessons'),
    ...(lectures.length ? [] : [el('p', { className: 'empty' }, 'No lessons yet. Start with New lesson.')]),
    ...lectures.map((l) =>
      el('section', { className: 'card' },
        el('h2', {}, l.title || l.id),
        el('p', { className: 'hint' }, summary(l)),
        el('div', { className: 'actions' },
          l.hasLesson && el('a', { href: `/?lesson=${l.id}` }, 'Open the lesson'),
          el('a', { href: `#progress/${l.id}` }, 'Progress and details'),
          deleteControls(l)))),
  )
}

// --- New lesson ---

function field(label, hint, props) {
  const input = el('input', props)
  return [el('label', {}, label, el('span', { className: 'hint' }, hint), input), input]
}

const DETAIL_FIELDS = [
  ['credit', 'Credit', 'Who made the lecture. Shown in the lesson.'],
  ['licence', 'Licence', 'For example CC BY 4.0. Needed before the lesson can be published.'],
  ['url', 'Link to the video', 'So students can open the right moment. Optional.'],
]

function showUpload() {
  const [titleLabel, title] = field('Lecture title', '', { required: true, maxLength: 120 })
  const [videoLabel, video] = field('Video', 'MP4, MKV, MOV or WebM.', {
    type: 'file', accept: '.mp4,.mkv,.mov,.webm', required: true })
  const [notesLabel, notes] = field('Notes', 'A PDF. Optional.', { type: 'file', accept: '.pdf' })
  const details = DETAIL_FIELDS.map(([name, label, hint]) => [name, ...field(label, hint, { maxLength: 300 })])
  const submit = el('button', { type: 'submit', className: 'main-action' }, 'Make the lesson')
  const status = el('p', { className: 'status', role: 'status' })

  const form = el('form', { className: 'form' }, titleLabel, videoLabel, notesLabel,
    ...details.map(([, label]) => label), el('div', {}, submit), status)
  form.onsubmit = async (e) => {
    e.preventDefault()
    submit.disabled = true
    showError('')
    let id = null
    try {
      const values = Object.fromEntries(details.map(([name, , input]) => [name, input.value]))
      id = (await api('POST', 'lectures', { title: title.value, ...values })).id
      for (const [kind, input] of [['video', video], ['notes', notes]]) {
        const file = input.files[0]
        if (!file) continue
        status.textContent = `Copying the ${kind}…`
        // Only the ending of the file's name is sent, never the name itself.
        const ending = file.name.split('.').pop().toLowerCase()
        await api('PUT', `lectures/${id}/${kind}/${encodeURIComponent(ending)}`, file, true)
      }
      await api('POST', `lectures/${id}/start`)
      location.hash = `#progress/${id}`
    } catch (error) {
      // Do not leave a half-uploaded lecture behind, unless only starting it failed.
      if (id && status.textContent && !error.message.startsWith('Another lesson')) {
        await api('DELETE', `lectures/${id}`).catch(() => {})
      }
      showError(error.message)
      status.textContent = ''
      submit.disabled = false
    }
  }
  screen.replaceChildren(el('h1', { className: 'home-title' }, 'New lesson'), form)
}

// --- Progress ---

async function showProgress(id) {
  const l = await api('GET', `lectures/${id}`)
  if (l.active) timer = setTimeout(() => route(true), 1500)
  if (JSON.stringify(l) === lastShown) return // nothing new: do not disturb the keyboard focus
  lastShown = JSON.stringify(l)

  const again = async () => {
    await api('POST', `lectures/${id}/start`)
    await route()
  }
  const answer = (yes) => async () => {
    await api('POST', `lectures/${id}/answer`, { yes })
    timer = setTimeout(() => route(true), 300)
  }

  const parts = [
    el('h1', { className: 'home-title' }, l.title || l.id),
    el('p', { className: 'status', role: 'status' }, summary(l)),
  ]
  if (l.question) {
    parts.push(el('section', { className: 'card' },
      el('h2', {}, 'Send this lecture to the AI model?'),
      el('p', { className: 'estimate' }, l.question),
      el('div', { className: 'actions' },
        button('Yes, send it', answer(true), 'main-action'), button('No', answer(false)))))
  }
  parts.push(el('ol', { className: 'steps' }, ...l.steps.map((s) =>
    el('li', {},
      el('span', { className: s.state }, STATE_NAMES[s.state]),
      el('span', {}, STEP_NAMES[s.name] || s.name, s.error && el('span', { className: 'credit' }, s.error))))))
  if (!l.active && !l.finished) parts.push(button(l.steps.length ? 'Carry on' : 'Start', again, 'main-action'))

  const found = [
    ...l.dropped.map((d) => `Left out "${d.title}": ${d.reason}`),
    ...l.problems.map((p) => `${p.verdict}: ${p.claimId}: ${p.reason}`),
    ...l.miscalculated.map((q) => `Wrong answer in ${q.ideaId}: marked ${q.marked}, but it should be ${q.calculated}`),
  ]
  if (l.finished) {
    parts.push(el('section', { className: 'card' },
      el('h2', {}, 'What the check found'),
      found.length ? el('ul', {}, ...found.map((t) => el('li', {}, t))) : el('p', {}, 'No problems found. Read it yourself too.'),
      el('div', { className: 'actions' }, el('a', { href: `/?lesson=${id}` }, 'Open the lesson'))))
    parts.push(el('section', { className: 'card' },
      el('h2', {}, 'Publish'),
      l.notPublishable.length
        ? el('p', {}, `Not ready: ${l.notPublishable.join('; ')}.`)
        : el('p', {}, l.onSite
          ? 'A copy is in the public site’s folder. It goes online when you commit and push it.'
          : 'This copies the lesson into the public site’s folder. It goes online when you commit and push it.'),
      !l.notPublishable.length && button(l.onSite ? 'Copy it again' : 'Copy to the public site', async () => {
        await api('POST', `lectures/${id}/publish`)
        await route()
      }, 'main-action')))
  }
  if (!l.active) {
    const inputs = DETAIL_FIELDS.map(([name, label, hint]) =>
      [name, ...field(label, hint, { maxLength: 300, value: l[name] || '' })])
    parts.push(el('section', { className: 'card' },
      el('h2', {}, 'Lecture details'),
      el('div', { className: 'form' }, ...inputs.map(([, label]) => label)),
      el('div', { className: 'actions' },
        button('Save details', async () => {
          await api('POST', `lectures/${id}`, Object.fromEntries(inputs.map(([name, , input]) => [name, input.value])))
          await route()
        }),
        deleteControls(l))))
  }
  screen.replaceChildren(...parts)
}

// --- which screen to show ---

async function route(isRefresh = false) {
  clearTimeout(timer)
  if (isRefresh !== true) {
    lastShown = ''
    showError('')
  }
  const [name, id] = location.hash.slice(1).split('/')
  try {
    if (name === 'upload') showUpload()
    else if (name === 'progress' && id) await showProgress(id)
    else await showLessons()
  } catch (e) {
    showError(e.message)
    if (name === 'progress' && isRefresh === true) timer = setTimeout(() => route(true), 3000)
  }
}

window.addEventListener('hashchange', () => route())
route()
