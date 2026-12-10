import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Activity, ArrowDownRight, ArrowUpRight, BriefcaseBusiness, Check, CheckCircle2,
  ChevronDown, ChevronRight, CircleHelp, Clock3, Command, ExternalLink, FileCheck2,
  FileText, Filter, Gauge, LayoutDashboard, LoaderCircle, LogOut, Menu, Plus,
  Search, Send, Settings2, ShieldCheck, Sparkles, Target, UserRound, X, RadioTower, RefreshCw, Trash2
} from "lucide-react";
import { api, get, patch, post } from "./api";

const NAV = [
  { id: "overview", label: "Overview", icon: LayoutDashboard },
  { id: "discover", label: "Discover jobs", icon: Search },
  { id: "applications", label: "Applications", icon: BriefcaseBusiness },
  { id: "approvals", label: "Approval centre", icon: FileCheck2 },
  { id: "profile", label: "My profile", icon: UserRound },
  { id: "sources", label: "Source registry", icon: RadioTower },
  { id: "discover-sources", label: "Find company boards", icon: Search },
  { id: "linkedin", label: "LinkedIn & portals", icon: ExternalLink }
];
const STATUSES = ["saved", "applied", "interview", "offer", "rejected", "withdrawn"];
const initialFilters = { keyword: "", country: "", work_mode: "", role: "" };
const initials = (name = "Candidate") => name.split(/\s+/).slice(0, 2).map(x => x[0]).join("").toUpperCase();

function App() {
  const [section, setSection] = useState("overview");
  const [candidate, setCandidate] = useState(null);
  const [jobs, setJobs] = useState([]);
  const [matches, setMatches] = useState([]);
  const [excludedJobs, setExcludedJobs] = useState([]);
  const [matchMethod, setMatchMethod] = useState("");
  const [applications, setApplications] = useState([]);
  const [materials, setMaterials] = useState([]);
  const [filters, setFilters] = useState(initialFilters);
  const [searchText, setSearchText] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [showProfile, setShowProfile] = useState(false);
  const [mobileNav, setMobileNav] = useState(false);
  const [editingProfile, setEditingProfile] = useState(false);
  const [profileForm, setProfileForm] = useState({});
  const [selectedApplication, setSelectedApplication] = useState(null);
  const [applicationHistory, setApplicationHistory] = useState([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [draftQuestion, setDraftQuestion] = useState("");
  const [draftAnswer, setDraftAnswer] = useState(null);
  const [draftMessage, setDraftMessage] = useState(null);
  const [providers, setProviders] = useState(null);
  const [discoverySources, setDiscoverySources] = useState([]);
  const [sourceForm, setSourceForm] = useState({ provider: "greenhouse", company_name: "", board_id: "", country: "India", company_website_url: "", careers_url: "" });
  const [sourceBusyId, setSourceBusyId] = useState(null);
  const [sourceSyncResult, setSourceSyncResult] = useState(null);
  const [boardCandidates, setBoardCandidates] = useState([]);
  const [boardDiscoveryForm, setBoardDiscoveryForm] = useState({company_name:"",careers_url:"",company_website_url:"",country:"India"});
  const [boardDiscoveryBusy, setBoardDiscoveryBusy] = useState(false);

  const candidateId = candidate?.id;
  const refreshSources = useCallback(async () => setDiscoverySources(await get("/api/v1/discovery-sources")), []);
  const refresh = useCallback(async (id = candidateId) => {
    if (!id) return;
    const [profile, jobRows, appRows, matchData] = await Promise.all([
      get(`/api/v1/candidates/${id}`),
      get("/api/v1/jobs?limit=100"),
      get(`/api/v1/candidates/${id}/applications`),
      get(`/api/v1/candidates/${id}/matches`)
    ]);
    setCandidate(profile); setProfileForm(profile); setJobs(jobRows);
    setApplications(appRows); setMatches(matchData.matches || []);
    setExcludedJobs(matchData.excluded_jobs || []); setMatchMethod(matchData.scoring_method || "");
  }, [candidateId]);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const health = await get("/health");
        const saved = localStorage.getItem("careerdemon.candidateId");
        if (!saved) { if (active) setShowProfile(true); return; }
        const [profile, jobRows, appRows, matchData] = await Promise.all([
          get(`/api/v1/candidates/${saved}`), get("/api/v1/jobs?limit=100"),
          get(`/api/v1/candidates/${saved}/applications`), get(`/api/v1/candidates/${saved}/matches`)
        ]);
        if (!active) return;
        setCandidate(profile); setProfileForm(profile); setJobs(jobRows);
        setApplications(appRows); setMatches(matchData.matches || []);
        setExcludedJobs(matchData.excluded_jobs || []); setMatchMethod(matchData.scoring_method || "");
        try { setProviders(await get("/api/v1/system/providers")); } catch { setProviders(null); }
        try { await refreshSources(); } catch { setDiscoverySources([]); }
        try { setBoardCandidates(await get("/api/v1/board-discovery")); } catch { setBoardCandidates([]); }
        setNotice(health.status === "ok" ? "Local API connected" : "API connection needs attention");
      } catch (e) { if (active) setError(`${e.message}. Start the FastAPI backend and check that it is listening on 127.0.0.1:8000.`); }
      finally { if (active) setLoading(false); }
    })();
    return () => { active = false; };
  }, [refreshSources]);

  const run = async (fn, success) => {
    setBusy(true); setError(""); setNotice("");
    try { await fn(); if (success) setNotice(success); }
    catch (e) { setError(e.message || "Something went wrong"); }
    finally { setBusy(false); }
  };
  const saveProfile = async (e) => {
    e.preventDefault();
    await run(async () => {
      let profile;
      if (candidateId) profile = await patch(`/api/v1/candidates/${candidateId}`, {
        full_name: profileForm.full_name, email: profileForm.email || null,
        headline: profileForm.headline || null, profile_summary: profileForm.profile_summary || null,
        target_roles: (profileForm.target_roles_text || (profileForm.target_roles || []).join(",")).split(",").map(x => x.trim()).filter(Boolean),
        preferred_countries: (profileForm.preferred_countries_text || (profileForm.preferred_countries || []).join(",")).split(",").map(x => x.trim()).filter(Boolean),
        preferred_work_modes: (profileForm.preferred_work_modes_text || (profileForm.preferred_work_modes || []).join(",")).split(",").map(x => x.trim()).filter(Boolean),
        master_resume_text: profileForm.master_resume_text || null
      });
      else profile = await post("/api/v1/candidates", {
        full_name: profileForm.full_name, email: profileForm.email || null,
        headline: profileForm.headline || null, profile_summary: profileForm.profile_summary || null,
        target_roles: (profileForm.target_roles_text || "Applied AI Engineer, Forward Deployed Engineer, Software Engineer").split(",").map(x => x.trim()).filter(Boolean),
        preferred_countries: (profileForm.preferred_countries_text || "India").split(",").map(x => x.trim()).filter(Boolean),
        preferred_work_modes: (profileForm.preferred_work_modes_text || "onsite,hybrid,remote").split(",").map(x => x.trim()).filter(Boolean)
      });
      localStorage.setItem("careerdemon.candidateId", profile.id);
      setCandidate(profile); setProfileForm(profile); setShowProfile(false); setEditingProfile(false);
      await refresh(profile.id);
    }, "Profile saved");
  };
  const filteredJobs = useMemo(() => jobs.filter(j => {
    const q = searchText.toLowerCase();
    return (!q || [j.title, j.company_name, j.location, j.description_text].some(v => (v || "").toLowerCase().includes(q))) &&
      (!filters.country || (j.country || "").toLowerCase().includes(filters.country.toLowerCase())) &&
      (!filters.work_mode || j.work_mode === filters.work_mode) &&
      (!filters.role || (j.title || "").toLowerCase().includes(filters.role.toLowerCase()));
  }), [jobs, searchText, filters]);
  const matchById = useMemo(() => new Map(matches.map(m => [m.job.id, m])), [matches]);
  const savedJobIds = useMemo(() => new Set(applications.map(a => a.job.id)), [applications]);
  const counts = useMemo(() => STATUSES.reduce((o, s) => ({ ...o, [s]: applications.filter(a => a.status === s).length }), {}), [applications]);
  const pendingMaterials = applications;
  const activeApps = applications.filter(a => !["rejected", "withdrawn"].includes(a.status)).length;

  const saveJob = (job) => run(async () => {
    await post("/api/v1/applications", { candidate_id: candidateId, job_id: job.id, status: "saved", application_url: job.application_url || job.canonical_url });
    await refresh();
  }, "Job added to your tracker");
  const updateDestination = (application, applicationUrl) => run(async () => {
    const result = await post(`/api/v1/jobs/${application.job.id}/application-destination`, {
      application_url: applicationUrl || null
    });
    await refresh();
    const hasPerApplicationOverride = application.application_url
      && application.application_url !== application.job.canonical_url
      && application.application_url !== (application.job.application_url || null);
    setSelectedApplication(current => current?.id === application.id ? {
      ...current,
      application_url: hasPerApplicationOverride
        ? application.application_url
        : result.application_url || application.job.canonical_url,
      job: {
        ...current.job,
        application_url: result.application_url,
        application_provider: result.application_provider,
        application_destination_type: result.application_destination_type
      }
    } : current);
  }, "Shared Apply destination saved. Domain recognition is not verification.");
  const updateStatus = (app, status) => run(async () => {
    await patch(`/api/v1/candidates/${candidateId}/applications/${app.id}`, { status });
    setSelectedApplication(current => current?.id === app.id ? { ...current, status } : current);
    await refresh();
    if (selectedApplication?.id === app.id) {
      const events = await get(`/api/v1/candidates/${candidateId}/applications/${app.id}/history`);
      setApplicationHistory(events);
    }
  }, "Application status updated");
  useEffect(() => {
    if (!candidateId || !selectedApplication || section !== "applications") { setApplicationHistory([]); return; }
    let active = true;
    setHistoryLoading(true);
    get(`/api/v1/candidates/${candidateId}/applications/${selectedApplication.id}/history`)
      .then(events => { if (active) setApplicationHistory(events); })
      .catch(e => { if (active) setError(`Could not load application history: ${e.message}`); })
      .finally(() => { if (active) setHistoryLoading(false); });
    return () => { active = false; };
  }, [candidateId, selectedApplication?.id, section]);

  const loadMaterials = async () => {
    const rows = await Promise.all(applications.map(async a => {
      const list = await get(`/api/v1/candidates/${candidateId}/applications/${a.id}/materials`);
      return list.map(item => ({ ...item, application: a }));
    }));
    setMaterials(rows.flat());
  };
  useEffect(() => { if (candidateId && section === "approvals") loadMaterials().catch(e => setError(e.message)); }, [candidateId, section, applications.length]);
  const generateAnswer = (app) => run(async () => {
    const draft = await post(`/api/v1/candidates/${candidateId}/jobs/${app.job.id}/application-answer`, { question: draftQuestion });
    setDraftAnswer({ app, draft });
  }, "Answer draft ready for review");
  const generateMessage = (app) => run(async () => {
    const draft = await post(`/api/v1/candidates/${candidateId}/jobs/${app.job.id}/recruiter-message`, { channel: "linkedin" });
    setDraftMessage({ app, draft });
  }, "Recruiter message ready for review");
  const approveMaterial = (kind, record) => run(async () => {
    const path = kind === "answer" ? "application-answer" : "recruiter-message";
    await post(`/api/v1/candidates/${candidateId}/applications/${record.app.id}/${path}/approve`, { approved: true, draft: record.draft });
    if (kind === "answer") setDraftAnswer(null); else setDraftMessage(null);
    await loadMaterials();
  }, "Approved and saved. Nothing was sent or submitted.");

  if (loading) return <div className="loading-screen"><div className="brand-mark"><Command size={22}/></div><LoaderCircle className="spin" size={22}/><span>Waking up your command centre…</span></div>;

  return <div className="app-shell">
    <aside className={`sidebar ${mobileNav ? "sidebar-open" : ""}`}>
      <div className="brand"><div className="brand-mark"><Command size={21}/></div><div><strong>career<span>daemon</span></strong><small>YOUR JOB SEARCH OS</small></div></div>
      <div className="workspace-label">WORKSPACE</div>
      <nav>{NAV.map(item => <button key={item.id} className={section === item.id ? "nav-item active" : "nav-item"} onClick={() => { setSection(item.id); setMobileNav(false); }}><item.icon size={18}/><span>{item.label}</span>{item.id === "approvals" && pendingMaterials.length > 0 && <i>{pendingMaterials.length}</i>}</button>)}</nav>
      <div className="sidebar-bottom"><div className="local-status"><span className="pulse-dot"/><div><b>Local environment</b><small>Private · localhost only</small></div><ShieldCheck size={17}/></div><button className="profile-mini" onClick={() => { setSection("profile"); setEditingProfile(true); }}><div className="avatar">{initials(candidate?.full_name)}</div><div><b>{candidate?.full_name || "Set up profile"}</b><small>{candidate?.headline || "Candidate workspace"}</small></div><Settings2 size={16}/></button></div>
    </aside>
    {mobileNav && <button className="mobile-scrim" onClick={() => setMobileNav(false)} aria-label="Close navigation"/>}
    <main className="main-area">
      <header className="topbar"><div className="topbar-left"><button className="icon-button mobile-menu" onClick={() => setMobileNav(true)}><Menu size={19}/></button><div className="breadcrumb">Workspace <ChevronRight size={14}/> <b>{NAV.find(n => n.id === section)?.label}</b></div></div><div className="topbar-right"><div className="api-pill"><span className="pulse-dot"/>{notice === "Local API connected" ? "API connected" : "Local mode"}</div><button className="icon-button" title="Profile settings" onClick={() => { setSection("profile"); setEditingProfile(true); }}><Settings2 size={18}/></button><div className="avatar avatar-small">{initials(candidate?.full_name)}</div></div></header>
      <div className="page-content">
        {error && <div className="alert alert-error"><CircleHelp size={17}/><span>{error}</span><button onClick={() => setError("")}><X size={16}/></button></div>}
        {notice && notice !== "Local API connected" && <div className="alert alert-success"><CheckCircle2 size={17}/><span>{notice}</span><button onClick={() => setNotice("")}><X size={16}/></button></div>}
        {!candidate && <SetupPanel onCreate={() => { setProfileForm({ full_name: "", target_roles_text: "Applied AI Engineer, Forward Deployed Engineer, Software Engineer", preferred_countries_text: "India", preferred_work_modes_text: "onsite,hybrid,remote" }); setShowProfile(true); }}/>}
        {candidate && section === "overview" && <Overview candidate={candidate} applications={applications} counts={counts} activeApps={activeApps} matches={matches} jobs={jobs} onNavigate={setSection} onRefresh={() => run(() => refresh(), "Workspace refreshed")} busy={busy} providers={providers}/>}
        {candidate && section === "discover" && <Discover jobs={filteredJobs} matches={matchById} excludedJobs={excludedJobs} matchMethod={matchMethod} savedIds={savedJobIds} searchText={searchText} setSearchText={setSearchText} filters={filters} setFilters={setFilters} onSave={saveJob} busy={busy}/>}
        {candidate && section === "applications" && <Applications apps={applications} onStatus={updateStatus} onSelect={setSelectedApplication} busy={busy}/>}
        {candidate && section === "approvals" && <Approvals materials={materials} pending={pendingMaterials} onAnswer={a => { setSelectedApplication(a); setDraftQuestion(""); }} onMessage={generateMessage} onGenerateAnswer={generateAnswer} onApprove={approveMaterial} draftQuestion={draftQuestion} setDraftQuestion={setDraftQuestion} draftAnswer={draftAnswer} draftMessage={draftMessage} busy={busy}/>}
        {candidate && section === "profile" && <Profile candidate={candidate} editing={editingProfile} setEditing={setEditingProfile} form={profileForm} setForm={setProfileForm} onSave={saveProfile} busy={busy}/>}
        {candidate && section === "sources" && <SourceRegistry sources={discoverySources} setSources={setDiscoverySources} form={sourceForm} setForm={setSourceForm} syncResult={sourceSyncResult} setSyncResult={setSourceSyncResult} busy={busy} setBusy={setBusy} sourceBusyId={sourceBusyId} setSourceBusyId={setSourceBusyId} setError={setError} setNotice={setNotice}/>}
        {candidate && section === "discover-sources" && <BoardDiscoveryWorkspace form={boardDiscoveryForm} setForm={setBoardDiscoveryForm} candidates={boardCandidates} setCandidates={setBoardCandidates} sources={discoverySources} setSources={setDiscoverySources} busy={boardDiscoveryBusy} setBusy={setBoardDiscoveryBusy} setError={setError} setNotice={setNotice}/>}
        {candidate && section === "linkedin" && <LinkedInDiscoveryWorkspace candidate={candidate} onImported={refresh} setError={setError} setNotice={setNotice}/>}
      </div>
    </main>
    {showProfile && <div className="modal-backdrop"><form className="modal profile-modal" onSubmit={saveProfile}><div className="modal-heading"><div><span className="eyebrow">LET'S GET STARTED</span><h2>Your candidate profile</h2><p>This is the source of truth for evidence-grounded AI drafts.</p></div><button type="button" className="icon-button" onClick={() => setShowProfile(false)}><X size={18}/></button></div><ProfileFields form={profileForm} setForm={setProfileForm}/><div className="modal-actions"><button type="submit" className="primary-button" disabled={busy}>{busy ? "Saving…" : "Save profile"} <ArrowUpRight size={16}/></button></div></form></div>}
    {selectedApplication && section === "applications" && <ApplicationDetail app={selectedApplication} history={applicationHistory} historyLoading={historyLoading} onClose={() => setSelectedApplication(null)} onStatus={updateStatus} onSaveDestination={updateDestination} onQuestion={a => { setSection("approvals"); setDraftQuestion(""); }} onMessage={a => { setSection("approvals"); generateMessage(a); }} busy={busy}/>} 
  </div>;
}

function SetupPanel({ onCreate }) { return <div className="setup-card"><div className="setup-icon"><Sparkles size={24}/></div><span className="eyebrow">WELCOME TO CAREERDAEMON</span><h1>Your next role,<br/><em>within reach.</em></h1><p>Build a focused job pipeline, discover relevant roles, and prepare application materials with a human in control at every step.</p><button className="primary-button" onClick={onCreate}>Create candidate profile <ArrowUpRight size={17}/></button><div className="setup-foot"><ShieldCheck size={15}/> Your data stays in your local environment.</div></div>; }

function Overview({ candidate, applications, counts, activeApps, matches, jobs, onNavigate, onRefresh, busy, providers }) {
  const latest = [...applications].sort((a,b) => new Date(b.updated_at)-new Date(a.updated_at)).slice(0,4);
  const conversion = applications.length ? Math.round((counts.interview + counts.offer) / applications.length * 100) : 0;
  return <><div className="welcome-row"><div><span className="eyebrow">YOUR COMMAND CENTRE</span><h1>Good to see you, {candidate.full_name.split(" ")[0]} <span className="wave">✳</span></h1><p>Here's the signal from your job search today.</p></div><button className="secondary-button" onClick={onRefresh} disabled={busy}><Activity size={16}/> Refresh data</button></div>
    <div className="hero-strip"><div className="hero-copy"><div className="hero-tag"><Sparkles size={13}/> YOUR SEARCH, IN FOCUS</div><h2>Make your next move<br/><span>count.</span></h2><p>One place to find the right opportunities and move each one forward.</p><button className="hero-button" onClick={() => onNavigate("discover")}>Explore opportunities <ArrowUpRight size={16}/></button></div><div className="hero-graphic"><div className="orbit orbit-one"/><div className="orbit orbit-two"/><div className="orbit-core"><Target size={34}/></div><div className="float-card float-top"><span className="float-dot"/><div><b>{matches.length} matches</b><small>Based on your profile</small></div></div><div className="float-card float-bottom"><div className="mini-bars"><i/><i/><i/><i/><i/></div><div><b>{activeApps} active</b><small>Applications in motion</small></div></div></div></div>
    <div className="stats-grid"><Stat icon={BriefcaseBusiness} label="Total applications" value={applications.length} note="Across your pipeline" tone="violet"/><Stat icon={Clock3} label="In progress" value={activeApps} note="Saved through offer" tone="blue"/><Stat icon={Target} label="Interview + offers" value={counts.interview + counts.offer} note={`${conversion}% pipeline conversion`} tone="green"/><Stat icon={Sparkles} label="Job matches" value={matches.length} note="Ranked for your profile" tone="amber"/></div>
    <div className="content-grid"><section className="panel"><div className="panel-heading"><div><h3>Application pipeline</h3><p>Where your opportunities stand</p></div><button className="text-button" onClick={() => onNavigate("applications")}>View tracker <ChevronRight size={15}/></button></div><div className="pipeline">{["saved","applied","interview","offer"].map((s,i)=><div className="pipeline-stage" key={s}><div className={`stage-count stage-${s}`}>{counts[s] || 0}</div><div className="stage-label">{s}</div><div className="stage-track"><i style={{width:`${applications.length ? (counts[s] / applications.length)*100 : 0}%`}}/></div></div>)}</div><div className="panel-divider"/><div className="panel-heading compact"><div><h3>Recent activity</h3><p>Your latest application updates</p></div></div>{latest.length ? <div className="activity-list">{latest.map(a=><div className="activity-item" key={a.id}><div className="company-mark">{(a.job.company_name || "?").slice(0,1)}</div><div className="activity-main"><b>{a.job.title}</b><small>{a.job.company_name || "Company"} · Updated {new Date(a.updated_at).toLocaleDateString()}</small></div><StatusPill status={a.status}/></div>)}</div> : <Empty text="Your activity will appear here when you save a job."/>}</section>
    <section className="panel side-panel"><div className="panel-heading"><div><h3>Recommended next</h3><p>Small steps, steady progress</p></div><Sparkles size={18} className="muted-icon"/></div><div className="next-step"><div className="step-icon step-violet"><Search size={17}/></div><div><b>Explore matched roles</b><p>Review opportunities ranked against your skills.</p><button onClick={() => onNavigate("discover")}>Open discovery <ArrowUpRight size={14}/></button></div></div><div className="next-step"><div className="step-icon step-green"><FileCheck2 size={17}/></div><div><b>Prepare application material</b><p>Draft answers and outreach, then approve before saving.</p><button onClick={() => onNavigate("approvals")}>Go to approvals <ArrowUpRight size={14}/></button></div></div><div className="provider-foot"><span className="pulse-dot"/><span>{providers?.default_provider ? `Inference default: ${providers.default_provider}` : "Local-first workflow"}</span><span className="provider-lock"><ShieldCheck size={14}/> Private</span></div></section></div>
    <div className="bottom-tip"><div className="tip-icon"><ShieldCheck size={17}/></div><p><b>Human approval stays in control.</b> CareerDaemon prepares material for your review. It never sends recruiter messages or submits applications automatically.</p></div>
  </>;
}
function Stat({icon:Icon,label,value,note,tone}) { return <div className="stat-card"><div className={`stat-icon ${tone}`}><Icon size={18}/></div><div className="stat-value">{value}</div><div className="stat-label">{label}</div><div className="stat-note">{note}</div></div>; }
function StatusPill({status}) { return <span className={`status-pill status-${status}`}>{status}</span>; }
function Empty({text}) { return <div className="empty-state"><div><CircleHelp size={19}/></div><p>{text}</p></div>; }

function Discover({jobs,matches,excludedJobs,matchMethod,savedIds,searchText,setSearchText,filters,setFilters,onSave,busy}) {
  const excludedById = new Map(excludedJobs.map(item => [item.job_id, item]));
  const visibleExcluded = jobs
    .filter(job => excludedById.has(job.id))
    .map(job => ({...job, exclusion_reasons: excludedById.get(job.id).exclusion_reasons}));
  const recommended = jobs.filter(job => matches.has(job.id));
  const excludedIds = new Set(excludedJobs.map(item => item.job_id));
  const review = jobs.filter(job => !matches.has(job.id) && !excludedIds.has(job.id));
  const [tab,setTab] = useState("all");
  const shown = tab === "recommended" ? recommended
    : tab === "excluded" ? visibleExcluded
    : tab === "review" ? review : jobs;
  return <>
    <div className="page-heading"><div><span className="eyebrow">OPPORTUNITY RADAR</span><h1>Find your next role.</h1><p>Understand profile fit and eligibility separately. Every active job remains searchable.</p></div><div className="result-count">{jobs.length} <span>results</span></div></div>
    <div className="search-panel"><div className="search-input"><Search size={18}/><input value={searchText} onChange={e=>setSearchText(e.target.value)} placeholder="Search title, company, skill or location…"/></div><div className="filter-row"><label><Filter size={15}/> FILTERS</label><input value={filters.country} onChange={e=>setFilters({...filters,country:e.target.value})} placeholder="Country"/><select value={filters.work_mode} onChange={e=>setFilters({...filters,work_mode:e.target.value})}><option value="">Any work mode</option><option value="remote">Remote</option><option value="hybrid">Hybrid</option><option value="onsite">On-site</option></select><input value={filters.role} onChange={e=>setFilters({...filters,role:e.target.value})} placeholder="Role contains…"/><button className="clear-filter" onClick={()=>setFilters(initialFilters)}>Clear</button></div></div>
    <div className="match-summary"><div><b>{recommended.length}</b><span>Recommended</span></div><div><b>{review.length}</b><span>Manual review</span></div><div><b>{visibleExcluded.length}</b><span>Fresher exclusions</span></div></div>
    <div className="match-tabs">{[["all","All jobs",jobs.length],["recommended","Recommended",recommended.length],["review","Manual review",review.length],["excluded","Excluded",visibleExcluded.length]].map(([key,label,count])=><button key={key} className={tab===key?"active":""} onClick={()=>setTab(key)}>{label}<span>{count}</span></button>)}</div>
    {matchMethod && <p className="match-method">{matchMethod}</p>}
    <div className="section-subhead"><h3>{tab==="all"?"All active opportunities":tab==="recommended"?"Recommended matches":tab==="excluded"?"Excluded by eligibility rules":"Manual review"} <span>{shown.length}</span></h3><span>Eligibility exclusions are not low match scores</span></div>
    {shown.length ? <div className="job-list">{shown.map(job=><JobCard key={job.id} job={job} match={matches.get(job.id)} exclusion={job.exclusion_reasons} saved={savedIds.has(job.id)} onSave={onSave} busy={busy}/>)}</div> : <Empty text="No jobs in this view. Try another tab or broaden your filters."/>}
  </>;
}
function JobCard({job,match,exclusion,saved,onSave,busy}) {
  return <article className="job-card">
    <div className="company-mark large">{(job.company_name||"?").slice(0,1)}</div>
    <div className="job-info">
      <div className="job-topline"><h3>{job.title}</h3>{match ? <span className="match-score"><Sparkles size={13}/>{match.match_score}% fit</span> : exclusion ? <span className="excluded-score">Fresher filter</span> : <span className="review-score">Manual review</span>}</div>
      <p>{job.company_name || "Company not specified"} <span>·</span> {job.location || job.country || "Location not specified"}</p>
      <div className="job-tags">{job.work_mode && <span>{job.work_mode}</span>}{job.employment_type && <span>{job.employment_type}</span>}<span>{job.experience_min_years == null ? "Min not stated" : job.experience_min_years}–{job.experience_max_years ?? "?"} yrs</span>{job.source_name && <span>via {job.source_name}</span>}{job.application_provider && <span>{job.application_provider} Apply</span>}</div>
      {match?.reasons?.map(reason=><p className="match-reason" key={reason}>{reason}</p>)}{exclusion?.map(reason=><p className="match-exclusion" key={reason}>{reason}</p>)}{!match&&!exclusion&&<p className="match-reason">No recommended match score above the current threshold. This is not an eligibility rejection.</p>}
    </div>
    <div className="job-actions">
      {job.application_url && <a href={job.application_url} target="_blank" rel="noreferrer" className="external-apply-link"><ExternalLink size={14}/> External Apply</a>}
      <a href={job.canonical_url} target="_blank" rel="noreferrer" className="icon-button" title="Open original posting"><ExternalLink size={17}/></a>
      <button className={saved?"saved-button":"save-button"} disabled={saved||busy} onClick={()=>onSave(job)}>{saved?<><Check size={15}/> Saved</>:<><Plus size={15}/> Track job}</>}</button>
    </div>
  </article>;
}

function Applications({apps,onStatus,onSelect,busy}) { return <><div className="page-heading"><div><span className="eyebrow">YOUR PIPELINE</span><h1>Applications.</h1><p>Keep every opportunity moving, from saved to offer.</p></div><div className="result-count">{apps.length} <span>tracked</span></div></div><div className="board-grid">{["saved","applied","interview","offer","rejected"].map(status=><section className="board-column" key={status}><div className="board-title"><span className={`board-dot dot-${status}`}/><b>{status}</b><i>{apps.filter(a=>a.status===status).length}</i></div>{apps.filter(a=>a.status===status).map(a=><article className="application-card" key={a.id} onClick={()=>onSelect(a)}><div className="application-company">{a.job.company_name||"Company"}<span>{new Date(a.updated_at).toLocaleDateString()}</span></div><h4>{a.job.title}</h4><p>{a.job.location || a.job.country || "Location not specified"}</p><div className="application-card-foot"><select aria-label="Update application status" value={a.status} onClick={e=>e.stopPropagation()} onChange={e=>onStatus(a,e.target.value)} disabled={busy}>{STATUSES.map(s=><option key={s}>{s}</option>)}</select><ChevronRight size={15}/></div></article>)}</section>)}</div>{apps.length===0&&<Empty text="Save a job from Discover to start your application pipeline."/>}</>; }

function ApplicationDetail({app,history,historyLoading,onClose,onStatus,onSaveDestination,onQuestion,onMessage,busy}) {
  const [destination,setDestination] = useState(app.job.application_url || "");
  const applicationDestination = app.application_url && app.application_url !== app.job.canonical_url
    ? app.application_url
    : app.job.application_url;
  useEffect(() => setDestination(app.job.application_url || ""), [app.id,app.job.application_url]);
  return <div className="modal-backdrop" onClick={onClose}><div className="modal detail-modal" onClick={e=>e.stopPropagation()}>
    <div className="modal-heading"><div><span className="eyebrow">APPLICATION WORKSPACE</span><h2>{app.job.title}</h2><p>{app.job.company_name}</p></div><button className="icon-button" onClick={onClose}><X size={18}/></button></div>
    <div className="detail-row"><span>Status</span><select value={app.status} onChange={e=>onStatus(app,e.target.value)} disabled={busy}>{STATUSES.map(s=><option key={s}>{s}</option>)}</select></div>
    <div className="detail-row"><span>Original listing</span><a href={app.job.canonical_url} target="_blank" rel="noreferrer">Open original posting <ExternalLink size={14}/></a></div>
    {applicationDestination && <div className="detail-row"><span>External Apply</span><a href={applicationDestination} target="_blank" rel="noreferrer">Open employer / ATS application <ExternalLink size={14}/></a></div>}
    <section className="destination-editor">
      <div><span className="eyebrow">APPLICATION DESTINATION</span><h3>Employer / ATS Apply URL</h3></div>
      <input type="url" value={destination} onChange={event=>setDestination(event.target.value)} placeholder="https://careers.example.com/jobs/123/apply" aria-label="Employer or ATS Apply URL"/>
      <small>{app.job.application_provider ? `Recognized domain: ${app.job.application_provider}. ` : "External destination. "}Domain recognition is informational only; CareerDaemon does not fetch or verify this URL.</small>
      <button className="secondary-button" disabled={busy} onClick={()=>onSaveDestination(app,destination.trim() || null)}>Save Apply URL</button>
    </section>
    <section className="application-history"><div className="history-heading"><div><span className="eyebrow">AUDIT TRAIL</span><h3>Status history</h3></div><span>{history.length} {history.length===1?"event":"events"}</span></div>
      {historyLoading ? <p className="history-empty">Loading status history…</p> : history.length ? <ol className="history-list">{history.map(event=><li key={event.id}><span className="history-marker"/><div className="history-event"><div className="history-event-top"><b>{event.from_status ? event.from_status + " → " + event.to_status : "Added as " + event.to_status}</b><time>{new Date(event.changed_at).toLocaleString()}</time></div>{event.note&&<p>{event.note}</p>}<small>Recorded by {event.changed_by}</small></div></li>)}</ol> : <p className="history-empty">No status events recorded yet.</p>}
    </section>
    <div className="detail-actions"><button className="secondary-button" onClick={()=>onQuestion(app)}><FileText size={16}/> Draft application answer</button><button className="secondary-button" onClick={()=>onMessage(app)}><Send size={16}/> Draft recruiter message</button></div>
    <p className="detail-note">AI-generated content is only saved after explicit approval. No message is sent and no application is submitted.</p>
  </div></div>;
}

function Approvals({materials,pending,onAnswer,onMessage,onGenerateAnswer,onApprove,draftQuestion,setDraftQuestion,draftAnswer,draftMessage,busy}) {
  const [answerApp, setAnswerApp] = useState(null);
  return <><div className="page-heading"><div><span className="eyebrow">HUMAN IN THE LOOP</span><h1>Approval centre.</h1><p>Review the content, verify every claim, then choose what to keep.</p></div><div className="approval-count"><ShieldCheck size={17}/>{materials.length} approved</div></div>
    {(draftAnswer||draftMessage)&&<div className="review-card"><div className="review-heading"><div><span className="eyebrow">REVIEW BEFORE APPROVAL</span><h3>{draftAnswer?"Application answer":"Recruiter message"}</h3></div><span className="review-status">Check the evidence before approving</span></div><div className="review-content"><b>{draftAnswer?.draft.question || draftMessage?.draft.subject || "LinkedIn outreach"}</b><p>{draftAnswer?.draft.answer || draftMessage?.draft.message}</p><div className="evidence-box"><b>Source evidence to verify</b>{(draftAnswer?.draft.source_evidence || draftMessage?.draft.source_evidence || []).map((e,i)=><span key={i}><CheckCircle2 size={13}/>{e}</span>)}</div><div className="review-actions"><button className="secondary-button" onClick={()=>draftAnswer?onApprove("answer",{...draftAnswer,draft:{...draftAnswer.draft,answer:window.prompt("Edit your answer",draftAnswer.draft.answer)||draftAnswer.draft.answer}}):onApprove("message",{...draftMessage,draft:{...draftMessage.draft,message:window.prompt("Edit your message",draftMessage.draft.message)||draftMessage.draft.message}})} disabled={busy}>Edit & approve</button><button className="primary-button" onClick={()=>onApprove(draftAnswer?"answer":"message",draftAnswer||draftMessage)} disabled={busy}>{busy?"Saving…":"Approve & save"} <Check size={16}/></button></div></div></div>}
    <div className="approval-workspace"><section className="panel"><div className="panel-heading"><div><h3>Prepare application material</h3><p>Select an application to generate a grounded draft.</p></div><Sparkles size={18} className="muted-icon"/></div>{pending.length?pending.map(a=><div className="approval-app" key={a.id}><div className="company-mark">{(a.job.company_name||"?").slice(0,1)}</div><div><b>{a.job.title}</b><small>{a.job.company_name} · {a.status}</small></div><div className="approval-app-actions"><button onClick={()=>onMessage(a)} disabled={busy}>Message</button><button onClick={()=>{setAnswerApp(a);onAnswer(a);}}>Answer</button></div></div>):<Empty text="No tracked applications yet. Save a role first to prepare materials."/>}
    {draftQuestion!==undefined&&<div className="question-composer"><label>APPLICATION QUESTION</label><select value={answerApp?.id || ""} onChange={e=>setAnswerApp(pending.find(a=>a.id===e.target.value)||null)}><option value="">Choose an application…</option>{pending.map(a=><option key={a.id} value={a.id}>{a.job.title} · {a.job.company_name}</option>)}</select><textarea value={draftQuestion} onChange={e=>setDraftQuestion(e.target.value)} placeholder="Enter the application question…"/><button className="primary-button" disabled={!draftQuestion.trim()||!answerApp||busy} onClick={()=>onGenerateAnswer(answerApp)}>Generate grounded answer <Sparkles size={15}/></button></div>}</section>
    <section className="panel"><div className="panel-heading"><div><h3>Approved materials</h3><p>Saved drafts, scoped to each application</p></div><FileCheck2 size={18} className="muted-icon"/></div>{materials.length?materials.map(m=><div className="material-row" key={m.id}><div className="material-icon"><FileText size={17}/></div><div><b>{m.material_type.replace("_"," ")}</b><small>{m.application.job.title} · {new Date(m.approved_at).toLocaleDateString()}</small></div><span className="approved-label"><CheckCircle2 size={13}/> Approved</span></div>):<Empty text="Approved answers and outreach drafts will appear here."/>}</section></div>
    <div className="bottom-tip"><div className="tip-icon"><ShieldCheck size={17}/></div><p><b>Approval is not submission.</b> Saved material is available to copy and use. CareerDaemon never sends or submits it on your behalf.</p></div>
  </>;
}

function Profile({candidate,editing,setEditing,form,setForm,onSave,busy}) { return <><div className="page-heading"><div><span className="eyebrow">YOUR SOURCE OF TRUTH</span><h1>Candidate profile.</h1><p>Keep your skills and preferences current so matching stays relevant.</p></div><button className="primary-button" onClick={()=>setEditing(!editing)}>{editing?"Cancel":"Edit profile"} <Settings2 size={16}/></button></div><form className="profile-layout" onSubmit={onSave}><section className="panel profile-main"><div className="profile-identity"><div className="profile-avatar">{initials(candidate.full_name)}</div><div><h2>{candidate.full_name}</h2><p>{candidate.headline || "Add a professional headline"}</p><span><span className="pulse-dot"/> Profile connected</span></div></div><div className="panel-divider"/>{editing?<ProfileFields form={form} setForm={setForm}/>:<div className="profile-read"><div><label>EMAIL</label><p>{candidate.email || "Not added"}</p></div><div><label>PROFILE SUMMARY</label><p>{candidate.profile_summary || "No summary yet."}</p></div><div><label>TARGET ROLES</label><div className="chip-list">{(candidate.target_roles||[]).map(x=><span key={x}>{x}</span>)}</div></div><div><label>PREFERRED LOCATIONS</label><div className="chip-list">{(candidate.preferred_countries||[]).map(x=><span key={x}>{x}</span>)}</div></div><div><label>WORK MODES</label><div className="chip-list">{(candidate.preferred_work_modes||[]).map(x=><span key={x}>{x}</span>)}</div></div><div><label>SKILLS</label><div className="chip-list">{(candidate.skills||[]).map(x=><span key={x.name}>{x.name}</span>)}</div></div></div>}{editing&&<div className="form-actions"><button type="submit" className="primary-button" disabled={busy}>{busy?"Saving…":"Save changes"} <Check size={16}/></button></div>}</section><section className="panel profile-side"><div className="panel-heading"><div><h3>Profile completeness</h3><p>Evidence quality starts here</p></div><Gauge size={18}/></div><div className="completeness"><div className="completeness-ring"><b>{Math.round([candidate.full_name,candidate.email,candidate.headline,candidate.profile_summary,candidate.master_resume_text,candidate.skills?.length].filter(Boolean).length/6*100)}%</b></div></div><div className="completeness-list">{[["Basic details",!!candidate.full_name&&!!candidate.email],["Professional headline",!!candidate.headline],["Profile summary",!!candidate.profile_summary],["Master resume",!!candidate.master_resume_text],["Skills",!!candidate.skills?.length]].map(([t,ok])=><div key={t}><span>{t}</span>{ok?<CheckCircle2 size={15} className="check-green"/>:<span className="todo-dot"/>}</div>)}</div><p className="profile-side-note"><ShieldCheck size={14}/> AI-generated claims are checked against the facts you provide.</p></section></form></>; }

function ProfileFields({form,setForm}) { const update=(k,v)=>setForm({...form,[k]:v}); return <div className="form-grid"><div className="field"><label>FULL NAME</label><input required value={form.full_name||""} onChange={e=>update("full_name",e.target.value)} placeholder="Your name"/></div><div className="field"><label>EMAIL</label><input type="email" value={form.email||""} onChange={e=>update("email",e.target.value)} placeholder="you@example.com"/></div><div className="field full"><label>PROFESSIONAL HEADLINE</label><input value={form.headline||""} onChange={e=>update("headline",e.target.value)} placeholder="e.g. Applied AI Engineer · Python · Product-minded"/></div><div className="field full"><label>PROFILE SUMMARY</label><textarea value={form.profile_summary||""} onChange={e=>update("profile_summary",e.target.value)} placeholder="Summarise your experience, strengths and what you're looking for…"/></div><div className="field full"><label>TARGET ROLES <small>Comma separated</small></label><input value={form.target_roles_text??(form.target_roles||[]).join(", ")} onChange={e=>update("target_roles_text",e.target.value)} placeholder="Applied AI Engineer, FDE, SDE-1"/></div><div className="field"><label>PREFERRED COUNTRIES</label><input value={form.preferred_countries_text??(form.preferred_countries||[]).join(", ")} onChange={e=>update("preferred_countries_text",e.target.value)} placeholder="India"/></div><div className="field"><label>WORK MODES</label><input value={form.preferred_work_modes_text??(form.preferred_work_modes||[]).join(", ")} onChange={e=>update("preferred_work_modes_text",e.target.value)} placeholder="onsite, hybrid, remote"/></div><div className="field full"><label>MASTER RESUME TEXT <small>Keep the canonical version here; tailored copies are separate.</small></label><textarea className="resume-textarea" value={form.master_resume_text||""} onChange={e=>update("master_resume_text",e.target.value)} placeholder="Paste your master resume text…"/></div></div>; }


function SourceRegistry({sources,setSources,form,setForm,syncResult,setSyncResult,busy,setBusy,sourceBusyId,setSourceBusyId,setError,setNotice}) {
  const enabledCount = sources.filter(source => source.enabled).length;
  const execute = async (operation, success) => {
    setBusy(true); setError(""); setNotice("");
    try { await operation(); if (success) setNotice(success); }
    catch (error) { setError(error.message || "Source registry operation failed."); }
    finally { setBusy(false); setSourceBusyId(null); }
  };
  const register = event => {
    event.preventDefault();
    execute(async () => {
      const payload = { ...form, company_name: form.company_name.trim(), board_id: form.board_id.trim(), country: form.country.trim() || null,
        company_website_url: form.company_website_url.trim() || null, careers_url: form.careers_url.trim() || null };
      for (const key of ["company_website_url", "careers_url"]) {
        if (payload[key] && !/^https?:\/\//i.test(payload[key])) throw new Error(key + " must start with http:// or https://");
      }
      await post("/api/v1/discovery-sources", payload);
      setForm({provider:"greenhouse",company_name:"",board_id:"",country:"India",company_website_url:"",careers_url:""});
      setSources(await get("/api/v1/discovery-sources"));
    }, "Discovery source registered");
  };
  const toggle = source => {
    setSourceBusyId(source.id);
    execute(async () => {
      await patch("/api/v1/discovery-sources/" + source.id, {enabled:!source.enabled});
      setSources(await get("/api/v1/discovery-sources"));
    }, source.enabled ? "Source disabled" : "Source enabled");
  };
  const remove = source => {
    if (!window.confirm("Remove " + source.company_name + " from the source registry? Existing discovered jobs will be kept.")) return;
    setSourceBusyId(source.id);
    execute(async () => {
      await api("/api/v1/discovery-sources/" + source.id,{method:"DELETE"});
      setSources(await get("/api/v1/discovery-sources"));
    }, "Source removed; discovered jobs were kept");
  };
  const sync = () => execute(async () => {
    const result = await post("/api/v1/discovery-sources/sync",{});
    setSyncResult(result);
    setSources(await get("/api/v1/discovery-sources"));
  }, "Enabled discovery sources synced");
  return <>
    <div className="page-heading"><div><span className="eyebrow">JOB DATA PIPELINE</span><h1>Source registry.</h1><p>Register public ATS boards, control which ones sync, and inspect per-company results.</p></div><button className="primary-button" onClick={sync} disabled={busy||enabledCount===0}><RefreshCw size={16}/> {busy?"Working…":"Sync enabled sources"}</button></div>
    <div className="stats-grid source-stats">
      <Stat icon={RadioTower} label="Registered boards" value={sources.length} note="Saved company career sources" tone="violet"/>
      <Stat icon={CheckCircle2} label="Enabled boards" value={enabledCount} note="Included in the next sync" tone="green"/>
      <Stat icon={Activity} label="New jobs in last sync" value={syncResult?.created ?? "—"} note="New job records" tone="blue"/>
      <Stat icon={RefreshCw} label="Source failures" value={syncResult?.failed_sources ?? "—"} note="Failures isolated per source" tone="amber"/>
    </div>
    <div className="content-grid source-layout">
      <section className="panel"><div className="panel-heading"><div><h3>Register a company board</h3><p>Use its public ATS board identifier, not a URL.</p></div><Plus size={18} className="muted-icon"/></div>
        <form className="form-grid source-form" onSubmit={register}>
          <div className="field"><label>ATS PROVIDER</label><select value={form.provider} onChange={e=>setForm({...form,provider:e.target.value})}><option value="greenhouse">Greenhouse</option><option value="lever">Lever</option><option value="ashby">Ashby</option><option value="smartrecruiters">SmartRecruiters</option><option value="workable">Workable</option><option value="recruitee">Recruitee</option><option value="personio">Personio</option><option value="teamtailor">Teamtailor</option><option value="breezy">Breezy HR</option><option value="remotive">Remotive (global remote)</option><option value="arbeitnow">Arbeitnow (global remote)</option><option value="remoteok">Remote OK (global remote)</option></select></div>
          <div className="field"><label>COUNTRY</label><input value={form.country} onChange={e=>setForm({...form,country:e.target.value})} placeholder="India"/></div>
          <div className="field"><label>COMPANY NAME</label><input required maxLength={240} value={form.company_name} onChange={e=>setForm({...form,company_name:e.target.value})} placeholder="Example Labs"/></div>
          <div className="field"><label>BOARD ID / SLUG</label><input required maxLength={180} value={form.board_id} onChange={e=>setForm({...form,board_id:e.target.value})} placeholder="examplelabs"/></div>
          <div className="field full"><label>COMPANY WEBSITE <small>Optional</small></label><input type="url" value={form.company_website_url} onChange={e=>setForm({...form,company_website_url:e.target.value})} placeholder="https://example.com"/></div>
          <div className="field full"><label>CAREERS PAGE <small>Optional</small></label><input type="url" value={form.careers_url} onChange={e=>setForm({...form,careers_url:e.target.value})} placeholder="https://example.com/careers"/></div>
          <div className="field full"><button className="primary-button" type="submit" disabled={busy||!form.company_name.trim()||!form.board_id.trim()}><Plus size={16}/> Register source</button></div>
        </form>
        <div className="source-provider-help"><b>Where do I find the board ID?</b><p>ATS board IDs are visible in the company’s public hosted careers URL. For global feeds Remotive, Arbeitnow and Remote OK, use board ID “all”. Register only public sources.</p></div>
      </section>
      <section className="panel"><div className="panel-heading"><div><h3>Registered companies</h3><p>{sources.length} sources · {enabledCount} enabled</p></div><button className="text-button" onClick={()=>execute(async()=>setSources(await get("/api/v1/discovery-sources")),"Sources refreshed")} disabled={busy}><RefreshCw size={14}/> Refresh</button></div>
        {sources.length ? <div className="source-list">{sources.map(source=><article className="source-card" key={source.id}>
          <div className="source-logo">{source.company_name.slice(0,1).toUpperCase()}</div><div className="source-main"><div className="source-title"><b>{source.company_name}</b><span className={source.enabled?"source-enabled":"source-disabled"}>{source.enabled?"Enabled":"Disabled"}</span></div><p>{source.provider} · {source.board_id}{source.country?" · "+source.country:""}</p><small>{source.last_synced_at?"Last sync "+new Date(source.last_synced_at).toLocaleString():"Not synced yet"}{source.last_sync_error?" · Last error: "+source.last_sync_error:""}</small></div>
          <div className="source-actions"><button className="secondary-button" disabled={busy} onClick={()=>toggle(source)}>{source.enabled?"Disable":"Enable"}</button><button className="icon-button" title="Remove source" disabled={busy} onClick={()=>remove(source)}><Trash2 size={16}/></button></div>
        </article>)}</div> : <Empty text="No boards registered. Add a Greenhouse, Lever or Ashby source to begin."/>}
      </section>
    </div>
    {syncResult && <section className="panel source-results"><div className="panel-heading"><div><h3>Latest sync report</h3><p>{syncResult.fetched} fetched · {syncResult.created} created · {syncResult.updated} updated · {syncResult.failed_sources} failed</p></div><CheckCircle2 size={18} className="muted-icon"/></div>
      {syncResult.sources?.length ? <div className="source-result-list">{syncResult.sources.map((item,index)=><div className="source-result" key={item.company_name+"-"+index}><div><b>{item.company_name}</b><small>{item.provider}</small></div><span>{item.error || item.fetched+" fetched · "+item.created+" new · "+item.updated+" updated"}</span></div>)}</div> : <Empty text="No enabled sources were available for sync."/>}
    </section>}
    <div className="bottom-tip"><div className="tip-icon"><ShieldCheck size={17}/></div><p><b>Public source registry.</b> Uses public Greenhouse, Lever, Ashby, SmartRecruiters, Workable, Recruitee, Personio, Teamtailor and Breezy HR feeds, plus public remote-job APIs from Remotive, Arbeitnow and Remote OK. It does not crawl login-protected portals or guess board IDs.</p></div>
  </>;
}


function LinkedInDiscoveryWorkspace({candidate,onImported,setError,setNotice}) {
  const defaultRoles = (candidate.target_roles || []).slice(0,4).join(" OR ");
  const [keywords,setKeywords] = useState(defaultRoles || "Applied AI Engineer OR Forward Deployed Engineer OR Software Engineer");
  const [location,setLocation] = useState((candidate.preferred_countries || ["India"])[0] || "India");
  const [posted,setPosted] = useState("week");
  const [workMode,setWorkMode] = useState("any");
  const [capture,setCapture] = useState({source:"linkedin_job",title:"",company:"",url:"",application_url:"",description:"",country:location,work_mode:""});
  const [saving,setSaving] = useState(false);
  const [showInstructions,setShowInstructions] = useState(true);
  const query = keywords.trim();
  const jobsUrl = useMemo(() => {
    const params = new URLSearchParams();
    if (query) params.set("keywords",query);
    if (location.trim()) params.set("location",location.trim());
    if (posted !== "any") params.set("f_TPR",posted === "day" ? "r86400" : posted === "month" ? "r2592000" : "r604800");
    if (workMode !== "any") params.set("f_WT",workMode === "remote" ? "2" : workMode === "hybrid" ? "3" : "1");
    return "https://www.linkedin.com/jobs/search/?" + params.toString();
  },[query,location,posted,workMode]);
  const postsUrl = useMemo(() => "https://www.linkedin.com/search/results/content/?" + new URLSearchParams({
    keywords: query ? query + ' (hiring OR "we are hiring" OR "job opening" OR vacancy)' : '"we are hiring" OR "job opening"',
    origin:"GLOBAL_SEARCH_HEADER"
  }).toString(),[query]);
  const portalLinks = useMemo(() => {
    const q = query || "entry level software engineer";
    const loc = location.trim() || "India";
    const google = site => "https://www.google.com/search?" + new URLSearchParams({q:"site:"+site+" "+q+" "+loc+" jobs"}).toString();
    return [
      {name:"Indeed India",url:"https://in.indeed.com/jobs?"+new URLSearchParams({q,l:loc}),note:"Job listings and employer application links"},
      {name:"Naukri",url:google("naukri.com"),note:"Search indexed Naukri listings"},
      {name:"Wellfound",url:google("wellfound.com/jobs"),note:"Startup roles and company applications"},
      {name:"Instahyre",url:google("instahyre.com"),note:"Technology and product roles"},
      {name:"Cutshort",url:google("cutshort.io"),note:"Startup and engineering openings"},
      {name:"Foundit",url:google("foundit.in"),note:"India job listings"},
      {name:"Remotive",url:"https://remotive.com/remote-jobs/search?"+new URLSearchParams({search:q}),note:"Remote-first roles"},
      {name:"Jobicy",url:"https://jobicy.com/jobs?"+new URLSearchParams({search:q}),note:"Remote job listings"},
      {name:"Remote OK",url:google("remoteok.com"),note:"Remote engineering and AI roles"},
      {name:"Arbeitnow",url:google("arbeitnow.com"),note:"Remote and European job listings"}
    ];
  },[query,location]);
  const saveCapture = async event => {
    event.preventDefault();
    setSaving(true);setError("");setNotice("");
    try {
      const postingUrl = new URL(capture.url.trim());
      if (!["http:", "https:"].includes(postingUrl.protocol)) throw new Error("Posting URL must use HTTP or HTTPS.");
      const applicationUrl = capture.application_url.trim();
      if (applicationUrl) {
        const parsedApplicationUrl = new URL(applicationUrl);
        if (!["http:", "https:"].includes(parsedApplicationUrl.protocol)) throw new Error("Application destination must use HTTP or HTTPS.");
      }
      const captureOrigin = postingUrl.origin;
      const sourceName = capture.source === "linkedin_post" ? "LinkedIn Posts (manual capture)" :
        capture.source === "linkedin_job" ? "LinkedIn Jobs (manual capture)" :
        capture.source + " · " + new URL(capture.url).hostname + " (manual capture)";
      const sourceUrl = capture.source.startsWith("linkedin") ? "https://www.linkedin.com" : captureOrigin;
      await post("/api/v1/jobs/ingest",{
        company:{name:capture.company.trim()},
        source:{name:sourceName,source_type:"manual",base_url:sourceUrl},
        job:{title:capture.title.trim(),canonical_url:capture.url.trim(),application_url:applicationUrl||null,description_text:capture.description.trim()||null,
          country:capture.country.trim()||null,work_mode:capture.work_mode||null,raw_payload:{captured_manually:true,origin:capture.source,original_posting_url:capture.url.trim(),external_application_url:applicationUrl||null}}
      });
      setCapture({...capture,title:"",company:"",url:"",application_url:"",description:""});
      await onImported();
      setNotice("Public job or hiring post added to CareerDaemon for matching and tracking.");
    } catch(error) { setError(error.message || "Could not import this job reference."); }
    finally { setSaving(false); }
  };
  return <>
    <div className="page-heading"><div><span className="eyebrow">MULTI-CHANNEL SOURCING</span><h1>LinkedIn & job portals.</h1><p>Search jobs, find hiring posts and capture external-application opportunities into one tracker.</p></div></div>
    <section className="panel linkedin-search-panel">
      <div className="panel-heading"><div><h3>Build your LinkedIn search</h3><p>Search the Jobs section and public job-related posts using your target roles.</p></div><ExternalLink size={18} className="muted-icon"/></div>
      <div className="form-grid">
        <div className="field full"><label>ROLE KEYWORDS</label><input value={keywords} onChange={e=>setKeywords(e.target.value)} placeholder='e.g. "Applied AI Engineer" OR "Forward Deployed Engineer"'/></div>
        <div className="field"><label>LOCATION</label><input value={location} onChange={e=>setLocation(e.target.value)} placeholder="India"/></div>
        <div className="field"><label>DATE POSTED</label><select value={posted} onChange={e=>setPosted(e.target.value)}><option value="day">Past 24 hours</option><option value="week">Past week</option><option value="month">Past month</option><option value="any">Any time</option></select></div>
        <div className="field"><label>WORKPLACE</label><select value={workMode} onChange={e=>setWorkMode(e.target.value)}><option value="any">Any</option><option value="remote">Remote</option><option value="hybrid">Hybrid</option><option value="onsite">On-site</option></select></div>
      </div>
      <div className="linkedin-actions">
        <a className="primary-button" href={jobsUrl} target="_blank" rel="noreferrer"><Search size={15}/> Search LinkedIn Jobs <ExternalLink size={13}/></a>
        <a className="secondary-button" href={postsUrl} target="_blank" rel="noreferrer"><Search size={15}/> Search LinkedIn Posts <ExternalLink size={13}/></a>
      </div>
      <div className="bottom-tip"><div className="tip-icon"><ShieldCheck size={17}/></div><p><b>Prioritize external Apply listings.</b> LinkedIn does not provide a reliable public search-link filter that excludes only Easy Apply jobs. The link opens normal results without enabling Easy Apply-only. Ignore cards marked Easy Apply; open a listing and choose <b>Apply</b> when it redirects to the employer or ATS. Confirm the destination on every job. CareerDaemon does not scrape your signed-in LinkedIn session or apply automatically.</p></div>
      <button className="text-button" onClick={()=>setShowInstructions(v=>!v)}>{showInstructions?"Hide":"Show"} search tips <ChevronDown size={14}/></button>
      {showInstructions && <ul className="linkedin-tips"><li>For job posts, switch LinkedIn search from Jobs to Posts and choose the Job posts content type.</li><li>Search posts for hiring announcements, referrals and recruiter-shared openings; verify the company careers page before applying.</li><li>Prefer listings that link to a company ATS or official careers page. Track the original LinkedIn URL as provenance if the post itself is the source.</li></ul>}
    </section>
    <section className="panel"><div className="panel-heading"><div><h3>Other job portals</h3><p>Search additional portals with the same role and location keywords.</p></div></div>
      <div className="portal-link-grid">{portalLinks.map(item=><a className="portal-link-card" key={item.name} href={item.url} target="_blank" rel="noreferrer"><b>{item.name}</b><small>{item.note}</small><span>Open search <ExternalLink size={12}/></span></a>)}</div>
    </section>
    <section className="panel manual-capture-panel"><div className="panel-heading"><div><h3>Import a job or hiring post</h3><p>Paste a public listing or post URL and its visible details. CareerDaemon will deduplicate it and run your existing matching workflow.</p></div><Plus size={18} className="muted-icon"/></div>
      <form className="form-grid" onSubmit={saveCapture}>
        <div className="field"><label>SOURCE</label><select value={capture.source} onChange={e=>setCapture({...capture,source:e.target.value})}><option value="linkedin_job">LinkedIn job listing</option><option value="linkedin_post">LinkedIn hiring post</option><option value="naukri">Naukri</option><option value="indeed">Indeed</option><option value="wellfound">Wellfound</option><option value="instahyre">Instahyre</option><option value="cutshort">Cutshort</option><option value="foundit">Foundit</option><option value="remotive">Remotive</option><option value="jobicy">Jobicy</option><option value="remoteok">Remote OK</option><option value="arbeitnow">Arbeitnow</option><option value="other">Other portal</option></select></div>
        <div className="field"><label>COMPANY</label><input required value={capture.company} onChange={e=>setCapture({...capture,company:e.target.value})} placeholder="Company name"/></div>
        <div className="field full"><label>JOB TITLE</label><input required value={capture.title} onChange={e=>setCapture({...capture,title:e.target.value})} placeholder="Applied AI Engineer"/></div>
        <div className="field full"><label>PUBLIC JOB OR POST URL</label><input required type="url" value={capture.url} onChange={e=>setCapture({...capture,url:e.target.value})} placeholder="https://www.linkedin.com/jobs/view/..."/></div>
        <div className="field full"><label>EXTERNAL APPLICATION URL <small>Optional · use the employer or ATS Apply destination</small></label><input type="url" value={capture.application_url} onChange={e=>setCapture({...capture,application_url:e.target.value})} placeholder="https://careers.example.com/jobs/123/apply"/></div>
        <div className="field"><label>COUNTRY</label><input value={capture.country} onChange={e=>setCapture({...capture,country:e.target.value})} placeholder="India"/></div>
        <div className="field"><label>WORK MODE</label><select value={capture.work_mode} onChange={e=>setCapture({...capture,work_mode:e.target.value})}><option value="">Not specified</option><option value="remote">Remote</option><option value="hybrid">Hybrid</option><option value="onsite">On-site</option></select></div>
        <div className="field full"><label>DESCRIPTION / POST TEXT <small>Paste only publicly visible text</small></label><textarea rows="5" value={capture.description} onChange={e=>setCapture({...capture,description:e.target.value})} placeholder="Paste the visible job description or hiring announcement…"/></div>
        <div className="field full"><button className="primary-button" type="submit" disabled={saving||!capture.title.trim()||!capture.company.trim()||!capture.url.trim()}>{saving?"Importing…":"Import into CareerDaemon"} <ArrowUpRight size={15}/></button></div>
      </form>
    </section>
  </>;
}

function BoardDiscoveryWorkspace({form,setForm,candidates,setCandidates,sources,setSources,busy,setBusy,setError,setNotice}) {
  const [results, setResults] = useState([]);
  const [filter, setFilter] = useState("pending");
  const visible = candidates.filter(item => filter === "all" || item.status === filter);
  const inspect = async event => {
    event.preventDefault();
    setBusy(true); setError(""); setNotice(""); setResults([]);
    try {
      const payload = {
        company_name: form.company_name.trim(),
        careers_url: form.careers_url.trim(),
        company_website_url: form.company_website_url.trim() || null,
        country: form.country.trim() || null
      };
      for (const key of ["careers_url", "company_website_url"]) {
        if (payload[key] && !/^https?:\/\//i.test(payload[key])) {
          throw new Error(key + " must start with http:// or https://");
        }
      }
      const discovered = await post("/api/v1/board-discovery", payload);
      const saved = await get("/api/v1/board-discovery");
      setCandidates(saved); setResults(discovered);
      setNotice(discovered.length ? "Company page inspected; candidates were checked with their provider APIs." : "No supported ATS board links were found on this careers page.");
    } catch (error) { setError(error.message || "Could not inspect careers page."); }
    finally { setBusy(false); }
  };
  const action = async (candidate, operation) => {
    setBusy(true); setError(""); setNotice("");
    try {
      const updated = await post("/api/v1/board-discovery/" + candidate.id + "/" + operation, {});
      setCandidates(await get("/api/v1/board-discovery"));
      if (operation === "add") setSources(await get("/api/v1/discovery-sources"));
      setNotice(operation === "add" ? "Verified board added to your source registry." : "Board candidate dismissed.");
      return updated;
    } catch (error) { setError(error.message || "Board review action failed."); }
    finally { setBusy(false); }
  };
  return <>
    <div className="page-heading"><div><span className="eyebrow">COMPANY INTELLIGENCE</span><h1>Find company boards.</h1><p>Inspect a public careers page for explicit ATS links, then verify candidates with the provider's public API.</p></div><div className="result-count">{candidates.length} <span>candidates</span></div></div>
    <section className="panel board-discovery-form"><div className="panel-heading"><div><h3>Inspect a company careers page</h3><p>Use the official careers page URL. No board ID is guessed.</p></div><Search size={18} className="muted-icon"/></div>
      <form className="form-grid" onSubmit={inspect}>
        <div className="field"><label>COMPANY NAME</label><input required maxLength={240} value={form.company_name} onChange={e=>setForm({...form,company_name:e.target.value})} placeholder="Example Labs"/></div>
        <div className="field"><label>COUNTRY</label><input value={form.country} onChange={e=>setForm({...form,country:e.target.value})} placeholder="India"/></div>
        <div className="field full"><label>PUBLIC CAREERS PAGE URL</label><input required type="url" value={form.careers_url} onChange={e=>setForm({...form,careers_url:e.target.value})} placeholder="https://example.com/careers"/></div>
        <div className="field full"><label>COMPANY WEBSITE <small>Optional</small></label><input type="url" value={form.company_website_url} onChange={e=>setForm({...form,company_website_url:e.target.value})} placeholder="https://example.com"/></div>
        <div className="field full"><button className="primary-button" type="submit" disabled={busy||!form.company_name.trim()||!form.careers_url.trim()}>{busy?"Inspecting…": "Inspect and verify boards"} <RefreshCw size={15}/></button></div>
      </form>
    </section>
    {results.length>0 && <section className="panel source-results"><div className="panel-heading"><div><h3>Results from this inspection</h3><p>{results.length} candidate reference(s)</p></div></div>{results.map(item=><div className="discovery-evidence" key={item.id}><b>{item.company_name} · {item.provider}</b><span>{item.board_url}</span><small>Evidence: {item.evidence_excerpt}</small></div>)}</section>}
    <section className="panel board-candidates-panel"><div className="panel-heading"><div><h3>Review discovered boards</h3><p>Only provider-verified candidates can be added to the sync registry.</p></div><select aria-label="Candidate status filter" value={filter} onChange={e=>setFilter(e.target.value)}><option value="pending">Pending review</option><option value="added">Added</option><option value="dismissed">Dismissed</option><option value="all">All candidates</option></select></div>
      {visible.length ? <div className="source-list">{visible.map(item=><article className="board-candidate" key={item.id}><div className="source-logo">{item.provider.slice(0,1).toUpperCase()}</div><div className="source-main"><div className="source-title"><b>{item.company_name}</b><span className={item.verified?"source-enabled":"source-disabled"}>{item.verified?"Provider verified":"Unverified"}</span><span className="source-disabled">{item.status}</span></div><p>{item.provider} · {item.board_id} · {item.country || "Country unspecified"}</p><a href={item.board_url} target="_blank" rel="noreferrer">{item.board_url} <ExternalLink size={12}/></a><small>Careers page: {item.careers_url}</small><small>Evidence: {item.evidence_excerpt}</small><small>{item.verification_note}{item.discovered_job_count===null?"":" · "+item.discovered_job_count+" published jobs"}</small></div>
        {item.status==="pending" && <div className="source-actions"><button className="primary-button" disabled={busy||!item.verified} onClick={()=>action(item,"add")}>Add to registry</button><button className="secondary-button" disabled={busy} onClick={()=>action(item,"dismiss")}>Dismiss</button></div>}</article>)}</div> : <Empty text="No candidates in this view. Inspect a public careers page to discover explicit ATS board links."/>}
    </section>
    <div className="bottom-tip"><div className="tip-icon"><ShieldCheck size={17}/></div><p><b>Evidence before registration.</b> CareerDaemon stores the source page and matched ATS reference, then asks the provider's public API to confirm it. Unverified candidates cannot be promoted automatically.</p></div>
  </>;
}

export default App;