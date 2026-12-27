import { API_BASE_URL } from "./config.js";

function App() {
  return (
    <main className="min-h-screen bg-slate-950 px-6 py-10 text-slate-100 sm:px-10">
      <div className="mx-auto flex min-h-[calc(100vh-5rem)] max-w-6xl flex-col">
        <header className="flex items-center justify-between border-b border-slate-800 pb-6">
          <div className="flex items-center gap-3">
            <img
              src="/marketinati-icon.svg"
              alt="Marketinati"
              className="h-10 w-10"
            />
            <span className="text-xl font-bold tracking-tight text-white">
              Marketinati
            </span>
          </div>
          <span className="rounded-full border border-slate-700 px-3 py-1 text-xs text-slate-300">
            Local development
          </span>
        </header>

        <section className="flex flex-1 flex-col justify-center py-20">
          <p className="mb-4 text-sm font-medium uppercase tracking-[0.2em] text-cyan-400">
            Evidence-led market research
          </p>
          <h1 className="max-w-3xl text-4xl font-semibold leading-tight tracking-tight text-white sm:text-6xl">
            Understand the market before you build.
          </h1>
          <p className="mt-6 max-w-2xl text-lg leading-8 text-slate-300">
            Marketinati helps explore customer needs, market demand, and
            competitors using traceable public evidence.
          </p>
          <div className="mt-10 inline-flex w-fit items-center gap-3 rounded-lg border border-slate-800 bg-slate-900 px-4 py-3 text-sm text-slate-300">
            <span className="h-2.5 w-2.5 rounded-full bg-emerald-400" />
            Frontend foundation is running
          </div>
        </section>

        <footer className="border-t border-slate-800 pt-5 text-xs text-slate-500">
          <p>API configuration: {API_BASE_URL}</p>
          <p className="mt-2">Marketinati · Local-first development</p>
        </footer>
      </div>
    </main>
  );
}

export default App;
