import { Link } from 'react-router'

import { SpecimenAnswer } from '../components/SpecimenAnswer'
import { Wordmark } from '../components/ui'

/** The public home page: what Knowrix is, shown with a real-looking answer, then how it works,
 * what it does when your documents are silent, and what happens to your documents. */
export function Landing() {
  return (
    <div className="min-h-svh">
      <header className="mx-auto flex max-w-6xl items-center justify-between gap-6 px-6 py-6">
        <Wordmark />
        <nav aria-label="Account" className="flex items-center gap-6">
          <Link to="/sign-in" className="font-bold underline-offset-4 hover:underline">
            Sign in
          </Link>
          <Link to="/register" className="rounded-control bg-ink px-4 py-2 font-bold text-paper hover:bg-ink/90">
            Create an account
          </Link>
        </nav>
      </header>

      <main>
        <section aria-labelledby="landing-title" className="mx-auto grid max-w-6xl items-center gap-12 px-6 pt-10 pb-20 lg:grid-cols-[minmax(0,26rem)_1fr] lg:gap-20 lg:pt-20">
          <div className="flex flex-col gap-6">
            <h1 id="landing-title" className="text-[2.75rem] leading-[1.05] font-bold tracking-[-0.02em] sm:text-[3.5rem]">
              Answers you can check.
            </h1>
            <p className="text-lg text-graphite">
              Upload your documents and ask questions in your own words. Knowrix answers only from
              what they say, shows the passage behind every statement, and tells you when they do
              not say.
            </p>
            <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
              <Link to="/register" className="rounded-control bg-ink px-5 py-2.5 text-lg font-bold text-paper hover:bg-ink/90">
                Create an account
              </Link>
              <Link to="/sign-in" className="font-bold underline underline-offset-4">
                Sign in
              </Link>
            </div>
          </div>
          <div className="border-l-4 border-highlighter pl-6 sm:pl-10">
            <SpecimenAnswer caption={false} />
          </div>
        </section>

        <section aria-labelledby="how-title" className="border-t border-rule bg-sheet">
          <div className="mx-auto max-w-6xl px-6 py-16">
            <h2 id="how-title" className="text-xl font-bold">
              How it works
            </h2>
            <ol className="mt-8 grid gap-10 md:grid-cols-3 md:gap-0">
              <Step n={1} title="Upload">
                PDF, Word, Markdown, HTML or plain text, up to 25 MB each. Knowrix reads the text,
                remembers each page and section, and prepares it for questions.
              </Step>
              <Step n={2} title="Ask">
                Ask the way you would ask a colleague. Knowrix finds the passages that matter, by
                meaning and by exact words, and writes the answer from them alone.
              </Step>
              <Step n={3} title="Check">
                Every statement carries a number; beside the answer, that number’s passage is shown
                with the quoted words highlighted. Open the document to read around it.
              </Step>
            </ol>
          </div>
        </section>

        <section aria-labelledby="silent-title" className="mx-auto grid max-w-6xl gap-10 px-6 py-16 md:grid-cols-2 md:gap-16">
          <div className="flex flex-col gap-3">
            <h2 id="silent-title" className="text-xl font-bold">
              When your documents do not say
            </h2>
            <p className="max-w-[52ch] text-graphite">
              If the passages Knowrix finds do not support an answer, it says so and tells you why,
              instead of filling the gap with something that sounds right. Answers that are only
              partly supported say which part is not.
            </p>
          </div>
          <figure aria-label="Example of a question your documents do not answer" className="flex flex-col gap-3">
            <p className="border-l-4 border-ink pl-4 text-lg font-bold">How many weeks of parental leave do we get?</p>
            <div className="border border-dashed border-graphite/60 px-5 py-4">
              <p className="text-lg font-bold">Not found in your documents</p>
              <p className="mt-1 text-graphite">Your documents do not seem to cover this.</p>
            </div>
          </figure>
        </section>

        <section aria-labelledby="private-title" className="border-t border-rule">
          <div className="mx-auto max-w-6xl px-6 py-16">
            <h2 id="private-title" className="text-xl font-bold">
              Your documents stay yours
            </h2>
            <ul className="mt-6 grid max-w-4xl gap-x-16 gap-y-4 text-graphite md:grid-cols-2">
              <li>Each account sees only its own documents, searches and conversations.</li>
              <li>To write an answer, only the passages it needs are sent to Claude, Anthropic’s model.</li>
              <li>Your sign-in is kept where the web page’s own code cannot read it.</li>
              <li>Knowrix runs on your own server; its code is open on GitHub.</li>
            </ul>
          </div>
        </section>
      </main>

      <footer className="border-t border-rule">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-6 py-6 text-sm text-graphite">
          <Wordmark className="text-base" />
          <a href="https://github.com/karthikeya0407/knowrix" className="underline underline-offset-4 hover:text-ink">
            Source code on GitHub
          </a>
        </div>
      </footer>
    </div>
  )
}

function Step({ n, title, children }: { n: number; title: string; children: string }) {
  return (
    <li className="flex flex-col gap-2 md:border-l md:border-rule md:px-8 md:first:border-l-0 md:first:pl-0">
      <p className="text-sm font-bold text-proof">Step {n}</p>
      <h3 className="text-lg font-bold">{title}</h3>
      <p className="text-graphite">{children}</p>
    </li>
  )
}
