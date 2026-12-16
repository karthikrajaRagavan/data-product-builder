import { Fragment, type ReactNode } from 'react'

/** **bold** inside a line, as text (never HTML). */
function inline(text: string): ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*)/g).map((part, index) =>
    part.startsWith('**') && part.endsWith('**') && part.length > 4 ? (
      <strong key={index} className="font-semibold text-ink">
        {part.slice(2, -2)}
      </strong>
    ) : (
      <Fragment key={index}>{part}</Fragment>
    ),
  )
}

/** The assistant's words, laid out for reading: paragraphs separated by a blank line, "- " lines as a bulleted list,
 * and **bold**. Only that: anything else is shown as typed. */
export function RichText({ text }: { text: string }) {
  const blocks = text.trim().split(/\n\s*\n/)
  return (
    <div className="flex flex-col gap-2.5">
      {blocks.map((block, index) => {
        const lines = block.split('\n').filter((line) => line.trim())
        const bullets = lines.filter((line) => /^\s*[-•]\s+/.test(line))
        if (bullets.length && bullets.length === lines.length)
          return (
            <ul key={index} className="flex list-disc flex-col gap-1 pl-5 marker:text-soft">
              {lines.map((line, i) => (
                <li key={i}>{inline(line.replace(/^\s*[-•]\s+/, ''))}</li>
              ))}
            </ul>
          )
        if (bullets.length) {   // a lead-in line followed by bullets, without a blank line between
          const first = lines.findIndex((line) => /^\s*[-•]\s+/.test(line))
          return (
            <div key={index} className="flex flex-col gap-1.5">
              <p>{inline(lines.slice(0, first).join(' '))}</p>
              <ul className="flex list-disc flex-col gap-1 pl-5 marker:text-soft">
                {lines.slice(first).map((line, i) => (
                  <li key={i}>{inline(line.replace(/^\s*[-•]\s+/, ''))}</li>
                ))}
              </ul>
            </div>
          )
        }
        return <p key={index}>{inline(lines.join(' '))}</p>
      })}
    </div>
  )
}
