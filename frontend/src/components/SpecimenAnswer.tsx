/**
 * The sign-in page's opening: what Knowrix does, shown rather than told. An example answer
 * whose claims point to the highlighted passages they came from.
 */
export function SpecimenAnswer({ caption = true }: { caption?: boolean }) {
  return (
    <figure aria-label="Example of an answer with its sources" className="flex flex-col gap-6">
      <div className="flex flex-col gap-3">
        <p className="text-graphite">How many days of paid holiday do we get?</p>
        <p className="text-lg leading-snug">
          Everyone gets 25 days of paid holiday a year
          <Cite n={1} />, and up to five unused days can be carried into the next year
          <Cite n={2} />.
        </p>
      </div>
      <ol className="flex flex-col gap-4">
        <li className="bg-sheet px-5 py-4">
          <p className="text-sm text-graphite">
            <span className="font-bold text-proof">1</span> Employee handbook, page 12
          </p>
          <p className="passage mt-1">
            In addition to public holidays, <mark>every employee receives 25 days of paid holiday
            each year</mark>, accrued monthly from the start date.
          </p>
        </li>
        <li className="bg-sheet px-5 py-4">
          <p className="text-sm text-graphite">
            <span className="font-bold text-proof">2</span> Leave policy 2026, section 4.2
          </p>
          <p className="passage mt-1">
            <mark>Up to five days of unused leave may be carried over</mark> and must be taken
            before the end of March.
          </p>
        </li>
      </ol>
      {caption && (
      <figcaption className="max-w-[46ch] text-graphite">
        Every answer shows the passages it came from. When your documents don’t say, Knowrix
        tells you instead of guessing.
      </figcaption>
      )}
    </figure>
  )
}

function Cite({ n }: { n: number }) {
  return (
    <sup className="ml-0.5 font-bold text-proof" aria-label={`source ${n}`}>
      {n}
    </sup>
  )
}
