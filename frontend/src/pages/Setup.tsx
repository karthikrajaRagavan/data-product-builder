import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CheckCircle2, Circle, CircleAlert, Copy, Loader2, MinusCircle } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router'
import { Button, Panel } from '../components/ui'
import { api, type SetupStep } from '../lib/api'
import { cn } from '../lib/cn'

const MARK = {
  ok: { icon: CheckCircle2, className: 'text-ok', label: 'Ready' },
  todo: { icon: CircleAlert, className: 'text-bad', label: 'Needs you' },
  waiting: { icon: Circle, className: 'text-soft', label: 'Waiting' },
  running: { icon: Loader2, className: 'animate-spin text-accent', label: 'Working' },
  optional: { icon: MinusCircle, className: 'text-soft', label: 'Optional' },
} as const

/** One step: its mark, what's wrong or right in plain words, and the button that fixes it. */
function StepRow({ step, onFix, busy }: { step: SetupStep; onFix: (value?: string) => void; busy: boolean }) {
  const [token, setToken] = useState('')
  const [copied, setCopied] = useState(false)
  const mark = MARK[step.state]
  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (token.trim()) onFix(token.trim())
  }
  return (
    <li className="flex gap-3 px-4 py-3.5">
      <mark.icon aria-label={mark.label} className={cn('mt-0.5 size-5 shrink-0', mark.className)} />
      <div className="flex min-w-0 flex-1 flex-col gap-2">
        <div>
          <h2 className="text-sm font-semibold">{step.title}</h2>
          <p className="max-w-[72ch] text-sm text-soft">{step.detail}</p>
          {!!step.items?.length && (
            <ul className="mt-1.5 flex max-w-[72ch] list-disc flex-col gap-1 pl-5 text-sm text-ink">
              {step.items.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          )}
          {step.howto && <p className="mt-1.5 max-w-[72ch] text-sm text-soft">{step.howto}</p>}
        </div>
        {step.sql && (
          <div className="flex items-start gap-2">
            <pre className="min-w-0 flex-1 overflow-x-auto rounded-[var(--radius-control)] bg-raised p-2 font-mono text-xs">
              {step.sql}
            </pre>
            <Button
              size="sm"
              variant="ghost"
              aria-label="Copy the SQL"
              onClick={() => navigator.clipboard.writeText(step.sql!).then(() => setCopied(true))}
            >
              <Copy aria-hidden className="size-4" /> {copied ? 'Copied' : 'Copy'}
            </Button>
          </div>
        )}
        {step.state === 'todo' && step.fix?.input === 'token' && (
          <form onSubmit={submit} className="flex max-w-xl gap-2">
            <input
              type="password"
              autoComplete="off"
              value={token}
              onChange={(e) => setToken(e.target.value)}
              placeholder="github_pat_…"
              aria-label="GitHub token"
              className="h-9 min-w-0 flex-1 rounded-[var(--radius-control)] border border-line bg-surface px-3 text-sm outline-none focus:border-accent"
            />
            <Button type="submit" variant="primary" disabled={!token.trim() || busy}>
              {busy && <Loader2 aria-hidden className="size-4 animate-spin" />} {step.fix.label}
            </Button>
          </form>
        )}
        {step.state === 'todo' && step.fix && !step.fix.input && (
          <div>
            <Button variant="primary" size="sm" disabled={busy} onClick={() => onFix()}>
              {busy && <Loader2 aria-hidden className="size-4 animate-spin" />} {step.fix.label}
            </Button>
          </div>
        )}
      </div>
    </li>
  )
}

/** Setup: what the app needs in this workspace, one step at a time, each with the button that puts it right. Shown
 * first while anything required is missing. */
export function Setup() {
  const queries = useQueryClient()
  const navigate = useNavigate()
  const setup = useQuery({
    queryKey: ['setup'],
    queryFn: api.setup,
    refetchInterval: (query) => (query.state.data?.steps.some((s) => s.state === 'running') ? 2_000 : false),
  })
  const fix = useMutation({
    mutationFn: ({ step, value }: { step: string; value?: string }) => api.fixSetup(step, value),
    onSettled: () => queries.invalidateQueries({ queryKey: ['setup'] }),
  })
  const where = setup.data?.where

  return (
    <div className="mx-auto flex max-w-4xl flex-col gap-6">
      <header className="max-w-[70ch]">
        <h1 className="text-2xl font-semibold tracking-tight">Setup</h1>
        <p className="mt-1 text-sm text-soft">
          What the app needs in this workspace. Each step says what's missing and has a button that fixes it, in order.
          {where && (
            <>
              {' '}It uses the catalog <strong className="text-ink">{where.catalog}</strong> (schemas{' '}
              {where.schemas.join(', ')}) and the GitHub repo <strong className="text-ink">{where.repo || 'not set'}</strong>,
              as set in the app's app.yaml.
            </>
          )}
        </p>
      </header>
      {fix.isError && (
        <p role="alert" className="text-sm text-bad">
          {(fix.error as Error).message}
        </p>
      )}
      <Panel>
        {setup.isLoading && (
          <p className="flex items-center gap-2 p-4 text-sm text-soft">
            <Loader2 aria-hidden className="size-4 animate-spin" /> Checking each step…
          </p>
        )}
        {setup.isError && (
          <p role="alert" className="p-4 text-sm text-bad">
            Couldn't check the setup: {(setup.error as Error).message}
          </p>
        )}
        {setup.data && (
          <ol className="divide-y divide-line">
            {setup.data.steps.map((step) => (
              <StepRow
                key={step.step}
                step={step}
                busy={fix.isPending && fix.variables?.step === step.step}
                onFix={(value) => fix.mutate({ step: step.step, value })}
              />
            ))}
          </ol>
        )}
      </Panel>
      <div className="flex items-center gap-3">
        <Button variant="primary" disabled={!setup.data?.ready} onClick={() => navigate('/?new=1')}>
          Start building data products
        </Button>
        <Button variant="ghost" onClick={() => setup.refetch()} disabled={setup.isFetching}>
          Check again
        </Button>
      </div>
    </div>
  )
}
