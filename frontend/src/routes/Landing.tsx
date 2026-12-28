import type { CSSProperties, ReactNode } from 'react'
import { Link } from 'react-router'

/** The public home page, in the "Timeless Classic" palette: a dark forest-green hero with film
 * grain, a centred headline beside a live preview of an answer, then the evidence behind the
 * product as a grid of cards, how it works, and what happens to your documents. */
export function Landing() {
  return (
    <div className="page-enter min-h-svh bg-forest text-lavender">
      <div className="grain overflow-hidden">
        <header className="mx-auto flex max-w-7xl items-center justify-between gap-3 px-5 py-5 sm:gap-6 sm:px-6 sm:py-6">
          <span className="inline-flex items-center gap-2.5 text-lg font-bold tracking-[-0.01em]">
            <Mark />
            Nexora
          </span>
          <nav aria-label="Account" className="flex items-center gap-2 sm:gap-3">
            <a href="#how-title" className="hidden px-3 py-2 text-lavender/70 hover:text-lavender md:block">
              How it works
            </a>
            <a href="#proof-title" className="hidden px-3 py-2 text-lavender/70 hover:text-lavender md:block">
              Results
            </a>
            <Link to="/sign-in" className="px-2 py-2 text-sm font-bold whitespace-nowrap hover:text-gold-light sm:px-3 sm:text-base">
              Sign in
            </Link>
            <Link to="/register" className="rounded-full bg-lavender px-3.5 py-2 text-sm font-bold whitespace-nowrap text-forest hover:bg-white sm:px-4 sm:text-base">
              Create an account
            </Link>
          </nav>
        </header>

        <main>
          {/* Hero: the claim on the left, the product proving it on the right. */}
          <section
            aria-labelledby="landing-title"
            className="mx-auto grid max-w-7xl items-center gap-12 px-6 pt-10 pb-20 lg:grid-cols-[1fr_1.05fr] lg:gap-10 lg:pt-16 lg:pb-28"
          >
            <div className="flex flex-col items-center gap-7 text-center lg:items-start lg:text-left">
              <p className="rounded-full border border-gold/50 px-3.5 py-1 text-sm text-gold-light">
                Evidence found for 78.6% of questions in the top five passages
              </p>
              <h1
                id="landing-title"
                className="bg-gradient-to-b from-lavender to-lavender/55 bg-clip-text text-[3rem] leading-[1.02] font-bold tracking-[-0.03em] text-transparent sm:text-[4.25rem]"
              >
                Answers you can check.
              </h1>
              <p className="max-w-[46ch] text-lg text-lavender/75">
                Ask your own documents a question. Nexora answers only from what they say, shows the
                passage behind every statement, and tells you when they do not say.
              </p>
              <div className="flex flex-wrap items-center justify-center gap-3 lg:justify-start">
                <Link to="/register" className="rounded-full bg-lavender px-6 py-3 text-lg font-bold text-forest hover:bg-white">
                  Create an account
                </Link>
                <Link to="/sign-in" className="rounded-full border border-lavender/30 px-6 py-3 text-lg font-bold hover:border-gold hover:text-gold-light">
                  Sign in
                </Link>
              </div>
            </div>

            <Preview />
          </section>
        </main>
      </div>

      {/* Built on: the stack, as plain words (no borrowed logos). */}
      <section aria-label="Built on" className="border-y border-lavender/10 bg-charcoal/40">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-center gap-x-10 gap-y-3 px-6 py-6 text-lavender/55">
          <span className="text-sm">Built on</span>
          {['PostgreSQL', 'pgvector', 'FastAPI', 'React', 'Claude', 'Docker'].map((name) => (
            <span key={name} className="text-lg font-bold tracking-[-0.01em]">
              {name}
            </span>
          ))}
        </div>
      </section>

      <section aria-labelledby="how-title" className="mx-auto max-w-7xl px-6 py-20">
        <h2 id="how-title" className="text-[2rem] font-bold tracking-[-0.02em]">
          How it works
        </h2>
        <ol className="mt-10 grid gap-5 md:grid-cols-3">
          <Step n={1} title="Upload">
            PDF, Word, Markdown, HTML or plain text, up to 25 MB each. Nexora reads the text,
            remembers each page and section, and prepares it for questions.
          </Step>
          <Step n={2} title="Ask">
            Ask the way you would ask a colleague. Nexora finds the passages that matter, by meaning
            and by exact words, and writes the answer from them alone.
          </Step>
          <Step n={3} title="Check">
            Every statement carries a number; beside the answer, that number’s passage is shown with
            the quoted words highlighted. Open the document to read around it.
          </Step>
        </ol>
      </section>

      {/* The evidence behind the product, as a dashboard of cards. */}
      <section aria-labelledby="proof-title" className="border-t border-lavender/10 bg-charcoal/30">
        <div className="mx-auto max-w-7xl px-6 py-20">
          <h2 id="proof-title" className="text-[2rem] font-bold tracking-[-0.02em]">
            Measured, not guessed
          </h2>
          <p className="mt-3 max-w-[60ch] text-lavender/70">
            Every stage was chosen by experiment on a 100-question benchmark: 70 questions with
            located evidence, and 30 the documents do not answer.
          </p>
          <div className="mt-10 grid gap-5 lg:grid-cols-3">
            <Card className="lg:col-span-2">
              <CardLabel>Evidence found in the top five passages</CardLabel>
              <ul className="mt-5 flex flex-col gap-3">
                <Bar label="By meaning" value={60.5} />
                <Bar label="By exact words" value={68.6} />
                <Bar label="Both, merged" value={72.1} />
                <Bar label="Merged and reranked" value={78.6} best />
              </ul>
            </Card>
            <Card>
              <CardLabel>Questions it should not answer</CardLabel>
              <p className="mt-4 text-[3.25rem] leading-none font-bold tracking-[-0.03em] text-gold">83%</p>
              <p className="mt-3 text-lavender/70">declined, while wrongly declining only 6% of answerable ones.</p>
            </Card>
            <Card>
              <CardLabel>When your documents do not say</CardLabel>
              <figure aria-label="Example of a question your documents do not answer" className="mt-4 flex flex-col gap-3">
                <p className="border-l-2 border-gold pl-3 font-bold">How many weeks of parental leave do we get?</p>
                <div className="rounded-lg border border-dashed border-lavender/30 px-4 py-3">
                  <p className="font-bold">Not found in your documents</p>
                  <p className="mt-1 text-sm text-lavender/65">Your documents do not seem to cover this.</p>
                </div>
              </figure>
            </Card>
            <Card>
              <CardLabel>Time per search</CardLabel>
              <p className="mt-4 text-[3.25rem] leading-none font-bold tracking-[-0.03em]">25–33 ms</p>
              <Sparkline />
              <p className="mt-2 text-sm text-lavender/65">On a laptop CPU; repeated searches about 12 ms.</p>
            </Card>
            <Card>
              <CardLabel>Your documents stay yours</CardLabel>
              <ul className="mt-4 flex flex-col gap-2.5 text-lavender/80">
                <Check>Each account sees only its own documents and conversations.</Check>
                <Check>To write an answer, only the passages it needs are sent to Claude, Anthropic’s model.</Check>
                <Check>Your sign-in is kept where the page’s own code cannot read it.</Check>
              </ul>
            </Card>
          </div>
        </div>
      </section>

      <section aria-labelledby="start-title" className="grain overflow-hidden">
        <div className="mx-auto flex max-w-7xl flex-col items-center gap-6 px-6 py-24 text-center">
          <h2 id="start-title" className="max-w-[18ch] text-[2.5rem] leading-tight font-bold tracking-[-0.02em]">
            Ask your documents something today.
          </h2>
          <div className="flex flex-wrap justify-center gap-3">
            <Link to="/register" className="rounded-full bg-lavender px-6 py-3 text-lg font-bold text-forest hover:bg-white">
              Create an account
            </Link>
            <a href="https://github.com/karthikeya0407/nexora" className="rounded-full border border-lavender/30 px-6 py-3 text-lg font-bold hover:border-gold hover:text-gold-light">
              Read the code
            </a>
          </div>
        </div>
      </section>

      <footer className="border-t border-lavender/10">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-6 py-6 text-sm text-lavender/60">
          <span className="inline-flex items-center gap-2 font-bold text-lavender">
            <Mark size={20} />
            Nexora
          </span>
          <a href="https://github.com/karthikeya0407/nexora" className="underline underline-offset-4 hover:text-lavender">
            Source code on GitHub
          </a>
        </div>
      </footer>
    </div>
  )
}

/** The hero's product preview: a grained panel with an answer card and two signal cards. */
function Preview() {
  return (
    <div className="grain relative overflow-hidden rounded-3xl border border-lavender/10 bg-[radial-gradient(120%_90%_at_70%_15%,#5b5b52_0%,#333333_42%,#141814_100%)] p-5 sm:p-8">
      <div className="flex flex-col gap-4">
        <figure aria-label="Example of an answer with its sources" className="rise rounded-2xl border border-lavender/15 bg-charcoal/70 p-5 backdrop-blur-md" style={delay(0.15)}>
          <p className="text-sm text-lavender/60">How many days of paid holiday do we get?</p>
          <p className="mt-2 text-lg leading-snug">
            Everyone gets 25 days of paid holiday a year
            <Cite n={1} />, and up to five unused days carry into the next year
            <Cite n={2} />.
          </p>
          <div className="mt-4 rounded-xl border border-lavender/10 bg-forest/60 px-4 py-3">
            <p className="text-sm text-lavender/60">
              <span className="font-bold text-gold-light">1</span> Employee handbook, page 12
            </p>
            <p className="passage-dark mt-1 font-serif text-[1.05rem] leading-relaxed">
              In addition to public holidays, <mark>every employee receives 25 days of paid holiday each year</mark>, accrued monthly.
            </p>
          </div>
        </figure>

        <div className="grid gap-4 sm:grid-cols-2">
          <div className="rise rounded-2xl border border-lavender/15 bg-charcoal/70 p-5 backdrop-blur-md" style={delay(0.35)}>
            <p className="text-sm text-lavender/60">Evidence check</p>
            <p className="mt-2 text-2xl font-bold">Strong</p>
            <div className="mt-3 flex gap-1.5" aria-hidden="true">
              {[1, 1, 1, 1, 0.35].map((o, i) => (
                <span key={i} className="h-2 flex-1 rounded-full bg-gold" style={{ opacity: o }} />
              ))}
            </div>
            <p className="mt-3 text-sm text-lavender/60">Answered from 2 passages. Weak evidence would be refused.</p>
          </div>
          <div className="rise rounded-2xl border border-lavender/15 bg-charcoal/70 p-5 backdrop-blur-md" style={delay(0.55)}>
            <p className="text-sm text-lavender/60">Searched two ways</p>
            <p className="mt-2 text-2xl font-bold">
              31 <span className="text-base font-normal text-lavender/60">ms</span>
            </p>
            <Sparkline />
            <p className="mt-1 text-sm text-lavender/60">By meaning and by exact words, then reranked.</p>
          </div>
        </div>
      </div>
    </div>
  )
}

const delay = (seconds: number): CSSProperties => ({ animationDelay: `${seconds}s` })

function Cite({ n }: { n: number }) {
  return (
    <sup className="ml-0.5 font-bold text-gold-light" aria-label={`source ${n}`}>
      {n}
    </sup>
  )
}

function Mark({ size = 26 }: { size?: number }) {
  return (
    <svg viewBox="0 0 28 28" width={size} height={size} aria-hidden="true" focusable="false">
      <rect width="28" height="28" rx="6" fill="var(--color-lavender)" />
      <rect x="6" y="15" width="16" height="6" rx="1" fill="var(--color-gold)" />
      <path d="M7 9h14M7 12h9" stroke="var(--color-forest)" strokeWidth="1.8" strokeLinecap="round" />
    </svg>
  )
}

function Step({ n, title, children }: { n: number; title: string; children: string }) {
  return (
    <li className="flex flex-col gap-3 rounded-2xl border border-lavender/10 bg-charcoal/40 p-6">
      <span className="grid size-9 place-items-center rounded-full border border-gold/60 font-bold text-gold-light">{n}</span>
      <h3 className="text-xl font-bold">{title}</h3>
      <p className="text-lavender/70">{children}</p>
    </li>
  )
}

function Card({ children, className = '' }: { children: ReactNode; className?: string }) {
  return <div className={`rounded-2xl border border-lavender/10 bg-forest/70 p-6 ${className}`}>{children}</div>
}

function CardLabel({ children }: { children: ReactNode }) {
  return <p className="text-sm text-lavender/60">{children}</p>
}

function Bar({ label, value, best = false }: { label: string; value: number; best?: boolean }) {
  return (
    <li className="grid grid-cols-[9.5rem_1fr_3.5rem] items-center gap-3 sm:grid-cols-[11rem_1fr_4rem]">
      <span className={`text-sm ${best ? 'font-bold text-lavender' : 'text-lavender/65'}`}>{label}</span>
      <span className="h-7 overflow-hidden rounded-md bg-lavender/10">
        <span className={`block h-full rounded-md ${best ? 'bg-gold' : 'bg-lavender/30'}`} style={{ width: `${value}%` }} />
      </span>
      <span className={`text-right font-bold tabular-nums ${best ? 'text-gold-light' : ''}`}>{value}%</span>
    </li>
  )
}

function Sparkline() {
  return (
    <svg viewBox="0 0 120 32" className="mt-3 h-8 w-full text-gold" aria-hidden="true" preserveAspectRatio="none">
      <path d="M0 22 L12 18 L24 24 L36 12 L48 16 L60 8 L72 14 L84 10 L96 17 L108 9 L120 13" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round" />
    </svg>
  )
}

function Check({ children }: { children: ReactNode }) {
  return (
    <li className="flex gap-2.5">
      <span aria-hidden="true" className="mt-1.5 size-2 shrink-0 rounded-full bg-gold" />
      <span>{children}</span>
    </li>
  )
}
