        // System variables
        let currentJobsPage = 1;
        const jobsLimit = 9;
        let selectedFile = null;
        let parsedUserId = null;
        let parsedSkillsList = [];
        let parsedResumeText = "";
        let chatHistory = [];
        let chartsInstance = {};
        let webRagMode = false;   // false = DB feed, true = Live Web RAG

        // Active composer state
        let activeComposerDraftId = null;
        let activeComposerJobId = null;

        // ── safeFetch: wraps fetch with timeout + friendly errors ──────────────
        async function safeFetch(url, options = {}, timeoutMs = 20000) {
            const controller = new AbortController();
            const tid = setTimeout(() => controller.abort(), timeoutMs);
            try {
                const res = await fetch(url, { ...options, signal: controller.signal });
                clearTimeout(tid);
                return res;
            } catch (err) {
                clearTimeout(tid);
                if (err.name === 'AbortError') throw new Error(`Request timed out: ${url}`);
                throw err;
            }
        }

        // Check system components availability on load
        window.addEventListener('DOMContentLoaded', async () => {
            await checkSystemStatus();
            await populateFilters();
            await loadJobsFeed(1);
            
            // Check for direct tab redirect in URL parameters (e.g. ?tab=analytics)
            const urlParams = new URLSearchParams(window.location.search);
            const tabParam = urlParams.get('tab');
            if (tabParam) {
                switchTab(tabParam);
            }
        });

        // Show Toast Notification
        function showToast(message, icon = '💡') {
            const toast = document.getElementById('toast');
            document.getElementById('toast-icon').textContent = icon;
            document.getElementById('toast-message').textContent = message;
            
            toast.classList.add('show');
            setTimeout(() => {
                toast.classList.remove('show');
            }, 4000);
        }

        // Check backend server status
        async function checkSystemStatus() {
            const statusText = document.getElementById('ai-status-text');
            try {
                const res = await fetch('/');
                const status = await res.json();
                
                if (status.ai_available) {
                    statusText.textContent = "AI Agent Pipeline: Active";
                    statusText.parentElement.classList.remove('text-slate-400');
                    statusText.parentElement.classList.add('text-green-400');
                } else {
                    statusText.textContent = "AI Agent Pipeline: Degraded (Mock Active)";
                    statusText.parentElement.classList.remove('text-slate-400');
                    statusText.parentElement.classList.add('text-yellow-400');
                }
            } catch (err) {
                console.error("Failed to connect to backend:", err);
                statusText.textContent = "API Server Connection Failed";
                statusText.parentElement.classList.remove('text-slate-400');
                statusText.parentElement.classList.add('text-red-400');
                showToast("Cannot establish connection to backend API server", "❌");
            }
        }

        // Tab Controller switching logic
        function switchTab(tabId) {
            // Hide all tab sections
            document.querySelectorAll('.tab-content').forEach(sec => sec.classList.add('hidden'));
            
            // Remove active classes from navigation items
            document.querySelectorAll('.nav-link').forEach(link => link.classList.remove('active'));

            // Show selected section
            const targetSec = document.getElementById(`sec-${tabId}`);
            if (targetSec) targetSec.classList.remove('hidden');

            // Set active class in menu
            const targetLink = document.getElementById(`nav-${tabId}`);
            if (targetLink) targetLink.classList.add('active');

            // Trigger specific page load actions
            if (tabId === 'analytics') {
                loadAnalytics();
            } else if (tabId === 'applications') {
                loadSentApplications();
            }
        }

        // ── Work mode badge helper ────────────────────────────────────────────
        function workModeBadge(mode) {
            const m = (mode || '').toLowerCase();
            if (m === 'remote')  return `<span class="badge-remote text-[10px] px-2 py-0.5 rounded-full font-bold font-mono">🌍 Remote</span>`;
            if (m === 'on-site' || m === 'onsite') return `<span class="badge-onsite text-[10px] px-2 py-0.5 rounded-full font-bold font-mono">🏢 On-Site</span>`;
            if (m === 'hybrid') return `<span class="badge-hybrid text-[10px] px-2 py-0.5 rounded-full font-bold font-mono">🔀 Hybrid</span>`;
            return '';
        }

        // ── Render job cards ─────────────────────────────────────────────────
        function renderJobCard(job) {
            const salary = (job.salary_min && job.salary_min > 0)
                ? `$${Math.round(job.salary_min/1000)}k – $${Math.round(job.salary_max/1000)}k`
                : 'Salary not listed';
            const badge = workModeBadge(job.work_mode);
            const expBadge = job.experience_level
                ? `<span class="bg-indigo-500/10 border border-indigo-500/20 text-indigo-400 text-[10px] px-2 py-0.5 rounded-full font-bold font-mono uppercase">💼 ${job.experience_level}</span>`
                : '';
            const skillsText = Array.isArray(job.skills)
                ? job.skills.join(', ')
                : (job.skills || '');
            const applyUrl = job.apply_url || '';
            const applyBtn = applyUrl
                ? `<a href="${applyUrl}" target="_blank" rel="noopener"
                        class="bg-orange-500 hover:bg-orange-600 text-white text-xs font-semibold px-4 py-1.5 rounded-full transition-all duration-300 whitespace-nowrap">
                        Apply Now ↗
                    </a>`
                : `<button class="bg-white/5 border border-white/10 hover:bg-orange-500 hover:border-orange-500 hover:text-white text-slate-300 text-xs font-semibold px-4 py-1.5 rounded-full transition-all duration-300"
                        onclick="applyToJobDirect(${job.id||0}, '${(job.title||'').replace(/'/g,'')}', '${(job.company||'').replace(/'/g,'')}', '${skillsText.replace(/'/g,'')}', 'Job details')">
                        Apply via Email
                    </button>`;
            return `
                <div class="glass-panel p-5 flex flex-col justify-between hover:border-orange-500/20 transition-all duration-300" style="min-height:210px">
                    <div>
                        <div class="flex items-start justify-between gap-2 mb-1">
                            <h3 class="font-bold text-slate-100 line-clamp-2 text-sm font-display flex-1">${job.title || 'Untitled'}</h3>
                            <span class="text-[10px] bg-slate-900 border border-white/5 text-slate-500 px-2 py-0.5 rounded uppercase font-semibold tracking-wider font-mono shrink-0">${job.source || 'db'}</span>
                        </div>
                        <p class="text-xs text-orange-400 font-semibold">${job.company || 'Unknown'} <span class="text-slate-500">•</span> <span class="text-slate-400">${job.location || ''}</span></p>
                        <div class="flex flex-wrap gap-1.5 mt-2">${badge} ${expBadge}</div>
                        <p class="text-xs text-slate-500 line-clamp-2 mt-2 leading-relaxed">${skillsText ? 'Skills: ' + skillsText.substring(0,80) + (skillsText.length > 80 ? '…' : '') : 'No skills listed'}</p>
                    </div>
                    <div class="flex items-center justify-between border-t border-white/5 pt-3 mt-3">
                        <span class="text-xs font-bold text-slate-300">${salary}</span>
                        ${applyBtn}
                    </div>
                </div>`;
        }

        // ── Load jobs database feed ──────────────────────────────────────────
        async function loadJobsFeed(page) {
            const container = document.getElementById('jobs-feed-container');
            const emptyState = document.getElementById('empty-state');
            const prevBtn = document.getElementById('btn-prev-jobs');
            const nextBtn = document.getElementById('btn-next-jobs');

            prevBtn.disabled = true;
            nextBtn.disabled = true;

            try {
                const filters = getActiveFilters();
                let url = `/jobs?page=${page}&limit=${jobsLimit}`;
                if (filters.work_mode) url += `&work_mode=${encodeURIComponent(filters.work_mode)}`;
                if (filters.job_type) url += `&job_type=${encodeURIComponent(filters.job_type)}`;
                if (filters.experience_level) url += `&experience_level=${encodeURIComponent(filters.experience_level)}`;
                if (filters.location) url += `&location=${encodeURIComponent(filters.location)}`;

                const res = await safeFetch(url);
                const data = await res.json();

                if (data.jobs && data.jobs.length > 0) {
                    if (emptyState) emptyState.classList.add('hidden');
                    container.innerHTML = data.jobs.map(job => renderJobCard(job)).join('');
                    document.getElementById('jobs-page-num').textContent = page;
                    currentJobsPage = page;
                    if (page > 1) prevBtn.disabled = false;
                    if (data.total > page * jobsLimit) nextBtn.disabled = false;
                } else {
                    container.innerHTML = '';
                    if (emptyState) {
                        emptyState.classList.remove('hidden');
                        emptyState.querySelector('h3').textContent = Object.keys(filters).length
                            ? 'No jobs match your filters' : 'No job suggestions yet';
                        emptyState.querySelector('p').textContent = Object.keys(filters).length
                            ? 'Try adjusting your filter selections.' : 'The system needs data to find matches for you. Load the dataset to get started.';
                    }
                }
            } catch (err) {
                console.error('Failed to load jobs:', err);
                container.innerHTML = `<div class="col-span-full py-12 text-center text-red-400">⚠️ Could not reach API server. Is it running?</div>`;
                if (emptyState) emptyState.classList.add('hidden');
            }
        }

        function changeJobsPage(direction) {
            if (!webRagMode) loadJobsFeed(currentJobsPage + direction);
        }

        // ── Filter state ────────────────────────────────────────────────────
        let activeFilters = {};

        async function populateFilters() {
            try {
                const res = await fetch('/jobs/filters');
                const data = await res.json();
                if (data.status === 'error' || !data.work_modes) return;

                const setOptions = (id, values) => {
                    const sel = document.getElementById(id);
                    if (!sel) return;
                    values.forEach(v => {
                        const opt = document.createElement('option');
                        opt.value = v;
                        opt.textContent = v.charAt(0).toUpperCase() + v.slice(1);
                        sel.appendChild(opt);
                    });
                };
                setOptions('filter-work-mode', data.work_modes || []);
                setOptions('filter-job-type', data.job_types || []);
                setOptions('filter-experience-level', data.experience_levels || []);
                setOptions('filter-location', data.locations || []);
            } catch (e) {
                console.warn('Failed to populate filters:', e);
            }
        }

        function getActiveFilters() {
            const read = (id) => document.getElementById(id)?.value || '';
            const f = {};
            const wm = read('filter-work-mode');
            const jt = read('filter-job-type');
            const el = read('filter-experience-level');
            const lo = read('filter-location');
            if (wm) f.work_mode = wm;
            if (jt) f.job_type = jt;
            if (el) f.experience_level = el;
            if (lo) f.location = lo;
            return f;
        }

        function clearFilters() {
            ['filter-work-mode', 'filter-job-type', 'filter-experience-level', 'filter-location'].forEach(id => {
                const el = document.getElementById(id);
                if (el) el.selectedIndex = 0;
            });
            const status = document.getElementById('filter-status');
            if (status) status.textContent = '';
            loadJobsFeed(1);
        }

        function onFilterChange() {
            const filters = getActiveFilters();
            const keys = Object.keys(filters);
            const status = document.getElementById('filter-status');
            if (status) status.textContent = keys.length ? `Filters: ${keys.length} active` : '';
            loadJobsFeed(1);
        }

        // Wire filter change events
        document.addEventListener('DOMContentLoaded', () => {
            ['filter-work-mode', 'filter-job-type', 'filter-experience-level', 'filter-location'].forEach(id => {
                const el = document.getElementById(id);
                if (el) el.addEventListener('change', onFilterChange);
            });
        });

        // ── Load dataset (empty state button) ────────────────────────────────
        async function loadDataset() {
            const btn = document.getElementById('load-data-btn');
            if (!btn) return;
            btn.disabled = true;
            btn.textContent = '⏳ Loading...';
            try {
                const res = await fetch('/data/load', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
                const data = await res.json();
                if (data.status === 'success') {
                    showToast(`Loaded ${data.indexed || data.loaded || 0} jobs into search index`, '✅');
                    document.getElementById('empty-state').classList.add('hidden');
                    loadJobsFeed(1);
                } else {
                    showToast(`Load failed: ${data.message || 'Unknown error'}`, '❌');
                }
            } catch (err) {
                showToast('Network error while loading data', '❌');
            } finally {
                btn.disabled = false;
                btn.textContent = '🔄 Load Data';
            }
        }

        // ── Web RAG toggle ───────────────────────────────────────────────────
        function toggleWebRag() {
            webRagMode = !webRagMode;
            const bar        = document.getElementById('web-rag-bar');
            const pag        = document.getElementById('jobs-pagination');
            const lblDataset = document.getElementById('lbl-dataset');
            const lblLive    = document.getElementById('lbl-live');
            const slider     = document.getElementById('toggle-slider');

            if (webRagMode) {
                slider.style.left = 'calc(50% - 1px)';
                lblDataset.className = 'w-1/2 text-center text-[10px] md:text-xs font-bold transition-all duration-300 z-10 text-slate-400';
                lblLive.className    = 'w-1/2 text-center text-[10px] md:text-xs font-bold transition-all duration-300 z-10 text-orange-500';
                
                bar.classList.add('open');
                pag.classList.add('hidden');
                showToast('Live Web RAG mode ON — searching real job APIs', '🌐');
                fetchWebJobs();
            } else {
                slider.style.left = '0.5px';
                lblDataset.className = 'w-1/2 text-center text-[10px] md:text-xs font-bold transition-all duration-300 z-10 text-orange-500';
                lblLive.className    = 'w-1/2 text-center text-[10px] md:text-xs font-bold transition-all duration-300 z-10 text-slate-400';
                
                bar.classList.remove('open');
                pag.classList.remove('hidden');
                loadJobsFeed(1);
            }
        }

        // ── Fetch live jobs via Web RAG endpoint ─────────────────────────────
        async function fetchWebJobs() {
            const query     = (document.getElementById('web-rag-query')?.value || 'data engineer').trim();
            const container = document.getElementById('jobs-feed-container');
            const status    = document.getElementById('web-rag-status');

            container.innerHTML = `
                <div class="col-span-full py-16 text-center text-slate-400">
                    <span class="inline-block animate-spin text-3xl mb-3">🌐</span>
                    <p class="text-sm">Fetching live jobs from RemoteOK, Arbeitnow, Jobicy, The Muse…</p>
                    <p class="text-xs text-slate-600 mt-2">This may take 5–15 seconds on first run</p>
                </div>`;
            if (status) status.textContent = 'Fetching…';

            try {
                const res  = await safeFetch('/jobs/search/web', {
                    method:  'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body:    JSON.stringify({ query, top_k: 12 }),
                }, 60000); // 60s timeout for live fetch + embedding

                const data = await res.json();

                if (data.matches && data.matches.length > 0) {
                    container.innerHTML = data.matches.map(job => renderJobCard(job)).join('');
                    if (status) status.textContent = `${data.fetched} fetched · ${data.matches_found} matched`;
                    showToast(`Found ${data.matches_found} live matches for "${query}"`, '🎯');
                } else if (data.error) {
                    container.innerHTML = `<div class="col-span-full py-12 text-center text-red-400">Error: ${data.error}</div>`;
                    if (status) status.textContent = 'Error';
                } else {
                    container.innerHTML = `<div class="col-span-full py-12 text-center text-slate-500">No live results found for "${query}".</div>`;
                    if (status) status.textContent = '0 results';
                }
            } catch (err) {
                console.error('Web RAG fetch failed:', err);
                container.innerHTML = `<div class="col-span-full py-12 text-center text-red-400">⚠️ ${err.message}</div>`;
                if (status) status.textContent = 'Failed';
            }
        }

        // File Selection Handlers
        function handleFileSelect(e) {
            const files = e.target.files || e.dataTransfer.files;
            if (files.length === 0) return;
            
            selectedFile = files[0];
            const fileInfo = document.getElementById('file-info');
            fileInfo.textContent = `Attached: ${selectedFile.name} (${Math.round(selectedFile.size / 1024)} KB)`;
            fileInfo.classList.remove('hidden');
        }

        // ── Input Mode Toggle Handlers ───────────────────────────────────────
        let inputMode = 'file';
        
        function toggleInputMode() {
            const btn = document.getElementById('btn-toggle-input-mode');
            const dropZone = document.getElementById('drop-zone');
            const pasteZone = document.getElementById('paste-zone');
            const fileInfo = document.getElementById('file-info');
            
            if (inputMode === 'file') {
                inputMode = 'text';
                btn.textContent = 'Upload File instead';
                dropZone.classList.add('hidden');
                pasteZone.classList.remove('hidden');
            } else {
                inputMode = 'file';
                btn.textContent = 'Paste Text instead';
                dropZone.classList.remove('hidden');
                pasteZone.classList.add('hidden');
                if (selectedFile) {
                    fileInfo.classList.remove('hidden');
                }
            }
        }
        
        function showPasteAreaDirect() {
            if (inputMode === 'file') {
                toggleInputMode();
            }
            setTimeout(() => {
                document.getElementById('paste-text-area').focus();
            }, 100);
        }

        async function analyzeResumeProfile() {
            if (inputMode === 'file') {
                await uploadResumeFile();
            } else {
                await analyzePastedText();
            }
        }

        // Upload resume file for OCR & parsing with 6-state UI machine
        async function uploadResumeFile() {
            if (!selectedFile) {
                showToast("Please drag & drop or select a resume file first!", "⚠️");
                return;
            }

            const uploadBtn = document.getElementById('btn-upload');
            const statusPanel = document.getElementById('upload-status-panel');
            const statusTitle = document.getElementById('status-title');
            const statusPercent = document.getElementById('status-percent');
            const statusBar = document.getElementById('status-bar');
            const statusDetail = document.getElementById('status-detail');
            
            const successAlert = document.getElementById('status-alert-success');
            const warnAlert = document.getElementById('status-alert-warning');
            const errorAlert = document.getElementById('status-alert-error');

            // Set state to Uploading (State 2)
            uploadBtn.disabled = true;
            statusPanel.classList.remove('hidden');
            successAlert.classList.add('hidden');
            warnAlert.classList.add('hidden');
            errorAlert.classList.add('hidden');
            
            statusTitle.textContent = "Uploading...";
            statusPercent.textContent = "15%";
            statusBar.style.width = "15%";
            statusDetail.textContent = "Sending file to server...";

            // Simulate progress phases
            let progress = 15;
            const interval = setInterval(() => {
                if (progress < 90) {
                    progress += 10;
                    statusPercent.textContent = `${progress}%`;
                    statusBar.style.width = `${progress}%`;
                    if (progress === 35) {
                        // State 3: Parsing
                        statusTitle.textContent = "Parsing...";
                        statusDetail.textContent = "Running PyMuPDF and pdfplumber extraction...";
                    }
                    if (progress === 55) {
                        statusDetail.textContent = "Running EasyOCR deep learning parser fallback...";
                    }
                    if (progress === 75) {
                        statusDetail.textContent = "Extracting skills tags & contact information...";
                    }
                }
            }, 500);

            try {
                const formData = new FormData();
                formData.append('file', selectedFile);

                const res = await fetch('/resume/upload', {
                    method: 'POST',
                    body: formData
                });
                const data = await res.json();
                
                clearInterval(interval);
                statusPercent.textContent = "100%";
                statusBar.style.width = "100%";

                if (res.status === 200 || res.status === 201) {
                    statusTitle.textContent = "Success";
                    statusDetail.textContent = "Analysis complete!";
                    showToast("Resume parsed successfully! Loading recommendations...", "✅");
                    
                    parsedUserId = data.user_id;
                    parsedSkillsList = data.skills || [];
                    parsedResumeText = `Candidate skills: ${parsedSkillsList.join(', ')}. Contact email: ${data.email || 'unknown@example.com'}`;

                    // Update UI profile display card
                    document.getElementById('parsed-profile-card').classList.remove('hidden');
                    document.getElementById('profile-email').textContent = data.email || 'unknown@example.com';
                    document.getElementById('profile-skills-count').textContent = parsedSkillsList.length;
                    document.getElementById('profile-skills').innerHTML = parsedSkillsList.map(s => `
                        <span class="text-[10px] bg-orange-500/10 border border-orange-500/20 text-orange-500 px-2 py-0.5 rounded-full font-semibold font-mono">${s}</span>
                    `).join('');

                    // Show Alert state (State 4: Success / State 5: Warn)
                    if (parsedSkillsList.length === 0) {
                        warnAlert.classList.remove('hidden');
                        document.getElementById('alert-warning-text').textContent = "Resume parsed, but no technical skills were extracted.";
                    } else {
                        successAlert.classList.remove('hidden');
                        document.getElementById('alert-success-text').textContent = `Successfully parsed resume and extracted ${parsedSkillsList.length} skills.`;
                    }

                    // Fetch Recommendations from LangGraph
                    await getRecommendations(parsedResumeText, parsedUserId);
                } else {
                    // State 6: Error
                    statusTitle.textContent = "Failed";
                    statusDetail.textContent = "OCR parser failed to extract resume text.";
                    errorAlert.classList.remove('hidden');
                    document.getElementById('alert-error-text').innerHTML = `<strong>${data.error || 'Parsing Failed'}</strong>: ${data.message || 'No readable text was found in the document.'}<br><em class="block mt-1 text-[10px] text-slate-400">${data.hint || ''}</em>`;
                    showToast("Failed to parse resume", "❌");
                }
            } catch (err) {
                clearInterval(interval);
                console.error("Resume analysis failed:", err);
                statusTitle.textContent = "Error";
                statusDetail.textContent = "A network error occurred.";
                errorAlert.classList.remove('hidden');
                document.getElementById('alert-error-text').textContent = "A network connection error occurred while communicating with the parser backend.";
                showToast("Network failure during resume parsing", "❌");
            } finally {
                uploadBtn.disabled = false;
            }
        }

        // Analyze pasted resume text fallback
        async function analyzePastedText() {
            const text = document.getElementById('paste-text-area').value.trim();
            if (!text || text.length < 50) {
                showToast("Please enter at least 50 characters of resume text!", "⚠️");
                return;
            }
            
            const uploadBtn = document.getElementById('btn-upload');
            const statusPanel = document.getElementById('upload-status-panel');
            const statusTitle = document.getElementById('status-title');
            const statusPercent = document.getElementById('status-percent');
            const statusBar = document.getElementById('status-bar');
            const statusDetail = document.getElementById('status-detail');
            
            const successAlert = document.getElementById('status-alert-success');
            const warnAlert = document.getElementById('status-alert-warning');
            const errorAlert = document.getElementById('status-alert-error');

            uploadBtn.disabled = true;
            statusPanel.classList.remove('hidden');
            successAlert.classList.add('hidden');
            warnAlert.classList.add('hidden');
            errorAlert.classList.add('hidden');
            
            statusTitle.textContent = "Parsing...";
            statusPercent.textContent = "30%";
            statusBar.style.width = "30%";
            statusDetail.textContent = "Analysing pasted text and matching profiles...";

            try {
                statusPercent.textContent = "70%";
                statusBar.style.width = "70%";
                statusDetail.textContent = "Running LangGraph recommender graph...";

                const res = await fetch('/recommendations', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        resume_text: text,
                        user_id: "anonymous"
                    })
                });
                const data = await res.json();
                
                statusPercent.textContent = "100%";
                statusBar.style.width = "100%";

                if (res.status === 200 && data.status === 'success' && data.recommendations) {
                    statusTitle.textContent = "Success";
                    statusDetail.textContent = "Analysis complete!";
                    showToast("Text analyzed successfully!", "✅");
                    
                    parsedUserId = data.user_id || "anonymous";
                    parsedSkillsList = data.recommendations.extracted_skills || [];
                    parsedResumeText = text;

                    // Update UI profile display card
                    document.getElementById('parsed-profile-card').classList.remove('hidden');
                    document.getElementById('profile-email').textContent = 'unknown@example.com';
                    document.getElementById('profile-skills-count').textContent = parsedSkillsList.length;
                    document.getElementById('profile-skills').innerHTML = parsedSkillsList.map(s => `
                        <span class="text-[10px] bg-orange-500/10 border border-orange-500/20 text-orange-500 px-2 py-0.5 rounded-full font-semibold font-mono">${s}</span>
                    `).join('');

                    if (parsedSkillsList.length === 0) {
                        warnAlert.classList.remove('hidden');
                        document.getElementById('alert-warning-text').textContent = "Pasted text analyzed, but no technical skills were extracted.";
                    } else {
                        successAlert.classList.remove('hidden');
                        document.getElementById('alert-success-text').textContent = `Successfully analyzed pasted text and extracted ${parsedSkillsList.length} skills.`;
                    }

                    // Fetch Recommendations from LangGraph
                    await getRecommendations(parsedResumeText, parsedUserId);
                } else {
                    statusTitle.textContent = "Failed";
                    statusDetail.textContent = "LangGraph analysis failed.";
                    errorAlert.classList.remove('hidden');
                    document.getElementById('alert-error-text').innerHTML = `<strong>Analysis Failed</strong>: ${data.message || 'The recommendations engine encountered an error.'}`;
                    showToast("Failed to analyze text", "❌");
                }
            } catch (err) {
                console.error("Text analysis failed:", err);
                statusTitle.textContent = "Error";
                statusDetail.textContent = "A network error occurred.";
                errorAlert.classList.remove('hidden');
                document.getElementById('alert-error-text').textContent = "A network connection error occurred while communicating with the recommendations backend.";
                showToast("Network failure during analysis", "❌");
            } finally {
                uploadBtn.disabled = false;
            }
        }

        // Query LangGraph for Job recommendations & Roadmap plan
        async function getRecommendations(resumeText, userId) {
            const listContainer = document.getElementById('recs-list');
            const placeholder = document.getElementById('recs-placeholder');
            
            placeholder.classList.add('hidden');
            listContainer.classList.remove('hidden');
            listContainer.innerHTML = `
                <div class="glass-panel p-12 text-center text-slate-400">
                    <span class="inline-block animate-spin text-2xl mb-2">⚡</span>
                    <p class="text-xs">Executing LangGraph JobRecommendationGraph Workflow Node Chain...</p>
                </div>
            `;

            try {
                const res = await fetch('/recommendations', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        resume_text: resumeText,
                        user_id: userId.toString()
                    })
                });
                const data = await res.json();
                
                if (data.status === 'success' && data.recommendations && data.recommendations.top_jobs && data.recommendations.top_jobs.length > 0) {
                    const recData = data.recommendations;
                    
                    // Render Job Matches List
                    listContainer.innerHTML = recData.top_jobs.map((job, index) => {
                        const badge = workModeBadge(job.work_mode);
                        const expBadge = job.experience_level
                            ? `<span class="bg-indigo-500/10 border border-indigo-500/20 text-indigo-400 text-[10px] px-2 py-0.5 rounded-full font-bold font-mono uppercase">💼 ${job.experience_level}</span>`
                            : '';
                        const salary = job.salary_range && job.salary_range.min
                            ? `<span class="text-xs text-slate-400 font-semibold font-mono">💰 $${Math.round(job.salary_range.min/1000)}k – $${Math.round(job.salary_range.max/1000)}k</span>`
                            : '';

                        return `
                        <div class="glass-panel p-5 border border-white/5 hover:border-orange-500/20 transition-all flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
                            <div class="space-y-1 flex-1">
                                <div class="flex items-center gap-2 flex-wrap">
                                    <span class="text-xs font-bold text-orange-500 font-mono">Rank #${index + 1}</span>
                                    <h4 class="font-bold text-slate-200 font-display text-base">${job.title}</h4>
                                    <span class="text-[10px] bg-slate-900 border border-white/5 text-slate-400 px-2 py-0.5 rounded font-mono">${job.location}</span>
                                    ${badge} ${expBadge}
                                </div>
                                <p class="text-xs text-slate-400 font-semibold">${job.company} <span class="text-slate-600">•</span> ${salary}</p>
                                
                                <!-- Match Reason -->
                                <p class="text-xs text-orange-400/90 font-medium leading-relaxed pt-1">🎯 ${job.match_reason || 'Highly relevant role matched by semantic similarity.'}</p>
                                
                                <!-- Scores grid -->
                                <div class="flex items-center gap-4 mt-3 text-[10px] text-slate-500 font-mono">
                                    <div>Combined Relevance: <span class="text-orange-500 font-bold">${Math.round(job.combined_score * 100)}%</span></div>
                                    <div>RAG match: <span class="text-slate-400 font-semibold">${Math.round(job.rag_score * 100)}%</span></div>
                                    <div>ML Classification: <span class="text-slate-400 font-semibold">${Math.round((job.ml_score || 0.8) * 100)}%</span></div>
                                </div>
                            </div>

                            <div class="flex flex-row md:flex-col items-center md:items-stretch gap-2 shrink-0 w-full md:w-auto">
                                ${job.apply_url ? `
                                    <a href="${job.apply_url}" target="_blank" rel="noopener" 
                                       class="bg-orange-500 hover:bg-orange-600 text-white text-center font-semibold text-xs px-5 py-2.5 rounded-lg transition-all shadow-md shadow-orange-500/10 whitespace-nowrap flex-1">
                                        Apply Now ↗
                                    </a>` : ''
                                }
                                <button class="bg-white/5 border border-white/10 hover:bg-orange-500 hover:border-orange-500 hover:text-white text-slate-300 font-semibold text-xs px-5 py-2.5 rounded-lg transition-all flex-1" onclick="applyToJobDirect(${job.id || 1}, '${job.title}', '${job.company}', '${parsedSkillsList.join(', ')}', 'Full description context')">
                                    Apply via Email
                                </button>
                            </div>
                        </div>`;
                    }).join('');

                    // Render Career Roadmap & Skill Gaps
                    if (recData.career_guidance) {
                        document.getElementById('roadmap-placeholder').classList.add('hidden');
                        document.getElementById('roadmap-container').classList.remove('hidden');

                        const guidance = recData.career_guidance;
                        
                        // Render Missing Skill Gaps
                        const gapList = document.getElementById('gap-skills-list');
                        const gaps = guidance.skill_gaps || {};
                        const missingSkills = gaps.missing_skills || [];
                        
                        if (missingSkills.length > 0) {
                            gapList.innerHTML = missingSkills.map(s => `
                                <span class="text-xs bg-red-500/10 border border-red-500/20 text-red-400 px-3 py-1 rounded font-semibold font-mono">${s}</span>
                            `).join('');
                        } else {
                            gapList.innerHTML = `<span class="text-xs text-slate-500">No major gaps identified! Good alignment.</span>`;
                        }

                        document.getElementById('gap-priority').textContent = gaps.learning_priority || 'Medium';
                        document.getElementById('gap-context').textContent = gaps.required_for_role || 'General skill reinforcement recommended.';
                        
                        const suggestRes = document.getElementById('gap-resources');
                        const resources = gaps.suggested_resources || [];
                        if (resources.length > 0) {
                            suggestRes.innerHTML = resources.map(r => `<li>${r}</li>`).join('');
                        } else {
                            suggestRes.innerHTML = `<li>Coursera: Distributed Systems Architecture</li><li>Official Apache Documentation</li>`;
                        }

                        // Render 6-month career development plan milestones
                        const timeline = document.getElementById('roadmap-timeline');
                        const plan = guidance.development_plan || {};
                        const milestones = plan.milestones || [];
                        
                        if (milestones.length > 0) {
                            timeline.innerHTML = milestones.map(m => `
                                <div class="relative">
                                    <span class="absolute -left-[29px] top-1 bg-slate-950 border-2 border-orange-500 rounded-full w-3.5 h-3.5 flex items-center justify-center"></span>
                                    <span class="text-[10px] text-orange-500 font-bold uppercase tracking-wider font-mono">${m.timeline || 'Phase'}</span>
                                    <h4 class="font-bold text-sm text-slate-200 mt-0.5 font-display">${m.achievement || 'Achievement'}</h4>
                                </div>
                            `).join('');
                        } else {
                            timeline.innerHTML = `
                                <div class="relative">
                                    <span class="absolute -left-[29px] top-1 bg-slate-950 border-2 border-orange-500 rounded-full w-3.5 h-3.5 flex items-center justify-center"></span>
                                    <span class="text-[10px] text-orange-500 font-bold uppercase tracking-wider font-mono">Months 1-2</span>
                                    <h4 class="font-bold text-sm text-slate-200 mt-0.5 font-display">Upskill: Spark Structured Streaming & Kafka Pipeline Management</h4>
                                </div>
                                <div class="relative">
                                    <span class="absolute -left-[29px] top-1 bg-slate-950 border-2 border-orange-500 rounded-full w-3.5 h-3.5 flex items-center justify-center"></span>
                                    <span class="text-[10px] text-orange-500 font-bold uppercase tracking-wider font-mono">Months 3-4</span>
                                    <h4 class="font-bold text-sm text-slate-200 mt-0.5 font-display">Scale: Cloud Architecture Certifications & containerized setups (Docker)</h4>
                                </div>
                            `;
                        }
                    }
                } else {
                    listContainer.innerHTML = `
                        <div class="glass-panel p-12 text-center text-slate-400">
                            <span class="text-4xl block mb-3">📭</span>
                            <p class="text-sm font-semibold mb-1">No job matches found in the index</p>
                            <p class="text-xs text-slate-500 mb-6">The vector DB index is empty or cannot be reached. Seed the database to load jobs.</p>
                            <button class="bg-orange-500 hover:bg-orange-600 text-white font-semibold text-xs px-6 py-2.5 rounded-lg transition-all" onclick="loadDatabaseIntoRag(this)">
                                Load RAG Data
                            </button>
                        </div>
                    `;
                }
            } catch (err) {
                console.error("Failed to query recommendations:", err);
                listContainer.innerHTML = `
                    <div class="glass-panel p-12 text-center text-slate-400">
                        <span class="text-4xl block mb-3">⚠️</span>
                        <p class="text-sm font-semibold mb-1">Failed to load job suggestions</p>
                        <p class="text-xs text-slate-500 mb-6">Query connection error: ${err.message || 'The backend RAG engine is currently unavailable.'}</p>
                        <button class="bg-orange-500 hover:bg-orange-600 text-white font-semibold text-xs px-6 py-2.5 rounded-lg transition-all" onclick="loadDatabaseIntoRag(this)">
                            Load RAG Data
                        </button>
                    </div>
                `;
            }
        }

        // Sub tab switcher inside Matcher (recs list vs roadmap)
        function switchSubTab(subTabId) {
            document.getElementById('sub-sec-recs').classList.add('hidden');
            document.getElementById('sub-sec-roadmap').classList.add('hidden');
            document.getElementById('btn-sub-recs').className = "px-5 py-2.5 border-b-2 border-transparent text-slate-400 text-sm font-semibold hover:text-slate-200 transition-all";
            document.getElementById('btn-sub-roadmap').className = "px-5 py-2.5 border-b-2 border-transparent text-slate-400 text-sm font-semibold hover:text-slate-200 transition-all";

            document.getElementById(`sub-sec-${subTabId}`).classList.remove('hidden');
            document.getElementById(`btn-sub-${subTabId}`).className = "px-5 py-2.5 border-b-2 border-orange-500 text-orange-500 text-sm font-semibold transition-all";
        }

        // SECTION: AI Chatbot Logic
        async function sendChatMessage() {
            const input = document.getElementById('chat-input');
            const query = input.value.trim();
            if (!query) return;

            input.value = "";
            const messagesContainer = document.getElementById('chat-messages');

            // Render User bubble
            messagesContainer.innerHTML += `
                <div class="flex items-start gap-3 justify-end">
                    <div class="chat-bubble-user p-4 text-xs md:text-sm max-w-[80%] leading-relaxed text-slate-200">
                        ${query}
                    </div>
                </div>
            `;
            messagesContainer.scrollTop = messagesContainer.scrollHeight;

            // Render loading bot bubble
            const botLoadingId = `bot-load-${Date.now()}`;
            messagesContainer.innerHTML += `
                <div id="${botLoadingId}" class="flex items-start gap-3">
                    <div class="w-8 h-8 rounded-full bg-orange-500/10 border border-orange-500/30 flex items-center justify-center text-xs">🤖</div>
                    <div class="chat-bubble-bot p-4 text-xs md:text-sm max-w-[80%] text-slate-500">
                        Analyzing career request context...
                    </div>
                </div>
            `;
            messagesContainer.scrollTop = messagesContainer.scrollHeight;

            try {
                const res = await fetch('/guidance/chat', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        message: query,
                        history: chatHistory,
                        resume_text: parsedResumeText
                    })
                });
                const data = await res.json();
                
                document.getElementById(botLoadingId).remove();

                if (data.status === 'success') {
                    const responseText = data.response;
                    
                    // Render actual assistant response
                    messagesContainer.innerHTML += `
                        <div class="flex items-start gap-3">
                            <div class="w-8 h-8 rounded-full bg-orange-500/10 border border-orange-500/30 flex items-center justify-center text-xs">🤖</div>
                            <div class="chat-bubble-bot p-4 text-xs md:text-sm max-w-[80%] leading-relaxed text-slate-200">
                                ${responseText}
                            </div>
                        </div>
                    `;
                    
                    // Update conversational memory state
                    chatHistory.push({ role: "user", content: query });
                    chatHistory.push({ role: "assistant", content: responseText });
                } else {
                    showToast("Coach agent failure to compile response", "❌");
                }
            } catch (err) {
                console.error("Chat failure:", err);
                document.getElementById(botLoadingId).remove();
                showToast("Chat system query network error", "❌");
            }

            messagesContainer.scrollTop = messagesContainer.scrollHeight;
        }

        function clearChat() {
            chatHistory = [];
            document.getElementById('chat-messages').innerHTML = `
                <div class="flex items-start gap-3">
                    <div class="w-8 h-8 rounded-full bg-orange-500/10 border border-orange-500/30 flex items-center justify-center text-xs">🤖</div>
                    <div class="chat-bubble-bot p-4 text-xs md:text-sm max-w-[80%] leading-relaxed">
                        Hello! I am your AI career coach. You can ask me career planning questions, request analysis of your resume profile, or inquire about trending skills. Upload a resume to get more customized, context-aware suggestions!
                    </div>
                </div>
            `;
            showToast("Conversation memory cleared", "🧹");
        }

        function sendQuickMessage(msg) {
            document.getElementById('chat-input').value = msg;
            sendChatMessage();
        }

        // SECTION: Analytics Dashboard metrics & Chart.js loaders
        async function loadAnalytics() {
            try {
                // Fetch metrics & chart metrics
                const [summaryRes, trendingRes, salaryRes, skillsRes, appsRes] = await Promise.all([
                    fetch('/dashboard/summary'),
                    fetch('/dashboard/trending-skills?days=30&top_k=10'),
                    fetch('/dashboard/salary-distribution'),
                    fetch('/dashboard/skills-demand?top_k=10'),
                    fetch('/dashboard/applications'),
                ]);

                const summary = await summaryRes.json();
                const trending = await trendingRes.json();
                const salary = await salaryRes.json();
                const skills = await skillsRes.json();
                const apps = await appsRes.json();

                // Update summary numbers
                if (summary.summary) {
                    const data = summary.summary;
                    document.getElementById('stat-total-jobs').textContent = data.total_jobs.toLocaleString();
                    document.getElementById('stat-total-apps').textContent = data.total_applications_sent.toLocaleString();
                    document.getElementById('stat-avg-salary').textContent = `$${data.average_salary.toLocaleString()}`;
                    document.getElementById('stat-top-loc').textContent = data.top_location.name;
                }

                // Render Chart 1: Trending Skills (Spark window metrics)
                if (trending.chart && trending.chart.trending_skills) {
                    const skillsData = trending.chart.trending_skills.slice(0, 8);
                    renderChart('trendingChart', 'bar', {
                        labels: skillsData.map(s => s.skill),
                        datasets: [{
                            label: 'Pipeline Job Postings',
                            data: skillsData.map(s => s.count),
                            backgroundColor: 'rgba(255, 90, 54, 0.75)',
                            borderColor: '#ff5a36',
                            borderWidth: 1.5
                        }]
                    }, { indexAxis: 'y' });
                }

                // Render Chart 2: Salary Distribution range segments
                if (salary.chart && salary.chart.distribution) {
                    const dist = salary.chart.distribution;
                    renderChart('salaryChart', 'doughnut', {
                        labels: dist.map(d => `$${(d.range_min/1000).toFixed(0)}k-${(d.range_max/1000).toFixed(0)}k`),
                        datasets: [{
                            data: dist.map(d => d.count),
                            backgroundColor: ['#ff5a36', '#8257e5', '#38bdf8', '#fbbf24', '#34d399', '#f43f5e'],
                            borderWidth: 0
                        }]
                    });
                }

                // Render Chart 3: Skills Demand index
                if (skills.analysis && skills.analysis.top_skills) {
                    const topSkills = skills.analysis.top_skills.slice(0, 8);
                    renderChart('skillsChart', 'bar', {
                        labels: topSkills.map(s => s.skill),
                        datasets: [{
                            label: 'Market Demand Weight',
                            data: topSkills.map(s => s.demand),
                            backgroundColor: 'rgba(130, 87, 229, 0.75)',
                            borderColor: '#8257e5',
                            borderWidth: 1.5
                        }]
                    });
                }

                // Render Chart 4 container fallback: Application Stats list
                const appList = document.getElementById('app-analytics-list');
                if (apps.analytics && apps.analytics.by_user) {
                    const byUser = apps.analytics.by_user;
                    if (byUser.length > 0) {
                        appList.innerHTML = byUser.map(u => `
                            <div class="flex items-center justify-between text-xs py-2 border-b border-white/5">
                                <span class="font-mono text-slate-400">Candidate: ${u.user_id}</span>
                                <span class="font-bold text-orange-500">${u.count} Applications</span>
                            </div>
                        `).join('');
                    } else {
                        appList.innerHTML = `<p class="text-xs text-center text-slate-500">No application submissions logged to graph database.</p>`;
                    }
                }

            } catch (err) {
                console.error("Failed to load dashboard metrics:", err);
                showToast("Analytics synchronization failed. Check system logs.", "❌");
            }
        }

        // Unified Chart.js rendering helper (resets previous contexts)
        function renderChart(canvasId, type, data, extraOptions = {}) {
            const ctx = document.getElementById(canvasId).getContext('2d');
            
            if (chartsInstance[canvasId]) {
                chartsInstance[canvasId].destroy();
            }

            chartsInstance[canvasId] = new Chart(ctx, {
                type: type,
                data: data,
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: {
                            display: type === 'doughnut',
                            position: 'bottom',
                            labels: {
                                color: '#94a3b8',
                                font: { size: 10, family: 'Inter' }
                            }
                        }
                    },
                    scales: type === 'doughnut' ? {} : {
                        x: { grid: { color: 'rgba(255,255,255,0.03)' }, ticks: { color: '#94a3b8', font: { size: 9 } } },
                        y: { grid: { color: 'rgba(255,255,255,0.03)' }, ticks: { color: '#94a3b8', font: { size: 9 } } }
                    },
                    ...extraOptions
                }
            });
        }

        // SECTION: Sent application tables log
        async function loadSentApplications() {
            const tbody = document.getElementById('applications-tbody');
            try {
                const res = await fetch('/applications?user_id=anonymous');
                const data = await res.json();
                
                if (data.status === 'success' && data.applications && data.applications.length > 0) {
                    tbody.innerHTML = data.applications.map(app => `
                        <tr class="hover:bg-white/5 transition-all">
                            <td class="p-4 font-mono font-semibold text-slate-300">${app.recipient_email}</td>
                            <td class="p-4 text-slate-400 line-clamp-1 mt-3">${app.subject}</td>
                            <td class="p-4 text-center">
                                <span class="inline-block px-2.5 py-1 bg-green-500/10 border border-green-500/20 rounded-full text-[10px] font-semibold text-green-500 uppercase tracking-wide">
                                    ${app.status || 'sent'}
                                </span>
                            </td>
                            <td class="p-4 text-right text-slate-500 font-mono text-xs">${new Date(app.sent_at).toLocaleString()}</td>
                        </tr>
                    `).join('');
                } else {
                    tbody.innerHTML = `<tr><td colspan="4" class="p-8 text-center text-slate-500">No sent applications logged to analytics.</td></tr>`;
                }
            } catch (err) {
                console.error("Failed to load applications log:", err);
                tbody.innerHTML = `<tr><td colspan="4" class="p-8 text-center text-red-400">Connection error. Could not retrieve applications log.</td></tr>`;
            }
        }

        // SECTION: AI Email Application composer operations
        async function applyToJobDirect(jobId, jobTitle, company, skills, jobDesc) {
            // Open backdrop and drawer sliders
            document.getElementById('composer-backdrop').classList.remove('hidden');
            const drawer = document.getElementById('composer-drawer');
            drawer.classList.remove('translate-x-full');
            
            // Set loader state active
            document.getElementById('comp-job-tag').textContent = `${jobTitle} • ${company}`;
            document.getElementById('composer-loader').classList.remove('hidden');
            document.getElementById('composer-form').classList.add('hidden');
            document.getElementById('btn-send-email').disabled = true;

            activeComposerJobId = jobId;

            try {
                // Query AutoGen EmailComposer to generate customized proposal copy
                const res = await fetch('/emails/draft', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        job_id: jobId,
                        job_title: jobTitle,
                        company: company,
                        user_skills: skills.split(', '),
                        job_description: jobDesc,
                        user_name: "John Doe" // Default applicant profile
                    })
                });
                const data = await res.json();
                
                document.getElementById('composer-loader').classList.add('hidden');
                
                if (data.status === 'success' && data.draft) {
                    const draft = data.draft;
                    activeComposerDraftId = data.draft_id;

                    // Fill fields
                    document.getElementById('comp-subject').value = draft.subject || `Application for ${jobTitle} at ${company}`;
                    document.getElementById('comp-body').value = draft.body || '';
                    document.getElementById('comp-to').value = "cofriend4@gmail.com"; // Set sample destination by default

                    document.getElementById('composer-form').classList.remove('hidden');
                    document.getElementById('btn-send-email').disabled = false;
                } else {
                    showToast("Email Composer Agent failed to structure proposal copy.", "❌");
                    closeComposer();
                }
            } catch (err) {
                console.error("Failed to compose draft proposal:", err);
                showToast("Network connection error. Could not call EmailComposerAgent.", "❌");
                closeComposer();
            }
        }

        function closeComposer() {
            document.getElementById('composer-backdrop').classList.add('hidden');
            document.getElementById('composer-drawer').classList.add('translate-x-full');
            activeComposerDraftId = null;
            activeComposerJobId = null;
        }

        // Send Email dispatch action
        async function dispatchComposerEmail() {
            const sendBtn = document.getElementById('btn-send-email');
            const recipient = document.getElementById('comp-to').value.trim();
            const subject = document.getElementById('comp-subject').value.trim();
            const body = document.getElementById('comp-body').value.trim();

            if (!recipient) {
                showToast("Please enter a recipient HR email!", "⚠️");
                return;
            }

            sendBtn.disabled = true;
            sendBtn.textContent = "Sending Email Pipeline...";

            try {
                // Call dispatch engine API
                const res = await fetch('/emails/send', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        draft_id: activeComposerDraftId,
                        recipient_email: recipient,
                        job_id: activeComposerJobId,
                        subject: subject,
                        body: body,
                        user_id: "anonymous"
                    })
                });
                const data = await res.json();
                
                if (data.status === 'success') {
                    showToast(`Email dispatched successfully to ${recipient}!`, "✉️");
                    closeComposer();
                } else {
                    showToast(`Failed to dispatch email: ${data.message}`, "❌");
                }
            } catch (err) {
                console.error("Email send API call failed:", err);
                showToast("Connection issue during application send command.", "❌");
            } finally {
                sendBtn.disabled = false;
                sendBtn.textContent = "Approve & Send Email";
            }
        }

        async function loadDatabaseIntoRag(btn) {
            if (btn) {
                btn.disabled = true;
                btn.textContent = "Loading...";
            }
            try {
                const res = await fetch('/data/load', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ limit: 1000 })
                });
                const data = await res.json();
                if (data.status === 'success') {
                    showToast(data.message, "✅");
                    if (parsedResumeText) {
                        await getRecommendations(parsedResumeText, parsedUserId || "anonymous");
                    } else {
                        setTimeout(() => location.reload(), 1500);
                    }
                } else {
                    showToast("Failed to load data: " + data.error, "❌");
                }
            } catch (err) {
                console.error("Load data failed:", err);
                showToast("Network error during data load", "❌");
            } finally {
                if (btn) {
                    btn.disabled = false;
                    btn.textContent = "Load RAG Data";
                }
            }
        }