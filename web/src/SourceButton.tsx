import { useState } from 'react'
import type { Source, SourceRef } from './lesson'
import { formatTime, videoLink } from './time'

type Props = {
  sourceRefs: SourceRef[]
  sources: Source[]
}

export default function SourceButton({ sourceRefs, sources }: Props) {
  const [open, setOpen] = useState(false)

  return (
    <div className="source">
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}>
        {open ? 'Hide where this came from' : 'Where this came from'}
      </button>
      {open && (
        <ul className="source-list">
          {sourceRefs.map((ref, i) => (
            <li key={i}>
              <SourceLine sourceRef={ref} source={sources.find((s) => s.id === ref.sourceId)} />
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function SourceLine({ sourceRef, source }: { sourceRef: SourceRef; source?: Source }) {
  if (!source) return <span>Unknown source ({sourceRef.sourceId})</span>

  let place = ''
  let link: string | undefined
  if (source.kind === 'video' && sourceRef.startSeconds !== undefined) {
    place = `at ${formatTime(sourceRef.startSeconds)}`
    if (source.url) link = videoLink(source.url, sourceRef.startSeconds)
  } else if (source.kind === 'notes' && sourceRef.page !== undefined) {
    place = `page ${sourceRef.page}`
  }
  const label = `${source.kind === 'video' ? 'Video' : 'Notes'}: ${source.title}${place ? `, ${place}` : ''}`

  return (
    <>
      {link ? (
        <a href={link} target="_blank" rel="noopener noreferrer">
          {label}
        </a>
      ) : (
        <span>{label}</span>
      )}
      {(source.credit || source.licence) && (
        <span className="credit">
          {[source.credit, source.licence].filter(Boolean).join(' · ')}
        </span>
      )}
    </>
  )
}
