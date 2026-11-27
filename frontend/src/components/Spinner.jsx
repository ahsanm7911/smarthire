export default function Spinner({ full }) {
  const spinner = (
    <span className="h-8 w-8 animate-spin rounded-full border-4 border-brand-100 border-t-brand-600" />
  )
  if (!full) return spinner
  return <div className="flex min-h-[50vh] items-center justify-center">{spinner}</div>
}
