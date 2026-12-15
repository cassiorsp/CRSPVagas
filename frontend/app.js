const { createApp } = Vue;

const STATUS_LABELS_PTBR = {
  ALL: 'Todas',
  NEW: 'Nova',
  READY: 'Pronta',
  NEEDS_REVIEW: 'Aguardando Revisão',
  APPLIED: 'Candidatada',
  DISCARDED: 'Descartada',
  ERROR: 'Erro',
};

const SEARCH_STATUS_PTBR = {
  SUCCESS: 'Sucesso',
  ERROR: 'Erro',
};

function installClosedByFallback() {
  if ('closedBy' in HTMLDialogElement.prototype) return;
  for (const dialog of document.querySelectorAll('dialog[closedby="any"]')) {
    let pressedOutside = false;
    const isOutside = (e) => {
      const r = dialog.getBoundingClientRect();
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
    };
    dialog.addEventListener('pointerdown', (e) => {
      pressedOutside = isOutside(e);
    });
    dialog.addEventListener('pointerup', (e) => {
      if (pressedOutside && isOutside(e)) dialog.close();
    });
  }
}

createApp({
  data() {
    return {
      activeTab: 'jobs',
      statusFilter: 'ALL',
      searchQuery: '',
      sortBy: 'score_desc',
      statusOptions: Object.entries(STATUS_LABELS_PTBR).map(([value, label]) => ({
        value,
        label,
      })),
      dashboard: {
        total_descobertas: 0,
        aprovadas_ia: 0,
        pre_preenchidas: 0,
        candidatadas: 0,
        contas_criadas: 0,
        buscas_executadas: 0,
      },
      jobs: [],
      searchRuns: [],
      accounts: [],
      systemSecrets: [],
      revealedPasswords: {},
      revealedSecrets: {},
      editAccount: null,
      deleteTarget: null,
      auditJob: null,
      showRawJson: false,
      secretForm: {
        secret_key: '',
        value: '',
        description: '',
      },
      newAccount: {
        domain: '',
        email: '',
        password: '',
        notes: '',
      },
      popularSites: [
        'geekhunter.com.br',
        'gupy.io',
        'linkedin.com',
        'programathor.com.br',
        'infojobs.com.br',
        'bairesdev.com',
        'wellfound.com',
        'toptal.com',
      ],
      profile: null,
      legacySkillsText: '',
      savingProfile: false,
      reprocessingId: null,
      reprocessingBulk: false,
      loadingInitial: true,
      refreshing: false,
      scanning: false,
      completingId: null,
      savingAccount: false,
      savingSecret: false,
      deletingAccount: false,
      lastUpdatedAt: null,
      toast: '',
      toastType: 'ok',
      toastTimer: null,
    };
  },
  computed: {
    filteredJobs() {
      const q = this.searchQuery.toLowerCase();
      let list = this.jobs;

      if (q) {
        list = list.filter((j) => {
          const text = [j.title, j.company, j.location, j.source]
            .filter(Boolean)
            .join(' ')
            .toLowerCase();
          return text.includes(q);
        });
      }

      const copy = [...list];
      if (this.sortBy === 'score_desc') {
        copy.sort((a, b) => (b.ai_score || 0) - (a.ai_score || 0));
      } else if (this.sortBy === 'score_asc') {
        copy.sort((a, b) => (a.ai_score || 0) - (b.ai_score || 0));
      } else if (this.sortBy === 'recent_desc') {
        copy.sort((a, b) => (b.id || 0) - (a.id || 0));
      }
      return copy;
    },
    lastUpdatedText() {
      if (!this.lastUpdatedAt) return 'Aguardando primeira leitura';
      return `Última atualização: ${this.lastUpdatedAt.toLocaleTimeString('pt-BR')}`;
    },
  },
  mounted() {
    installClosedByFallback();
    this.refreshAll().finally(() => {
      this.loadingInitial = false;
    });
    setInterval(() => this.refreshAll(), 15000);
  },
  methods: {
    translateStatus(status) {
      return STATUS_LABELS_PTBR[status] || status;
    },
    translateSearchStatus(status) {
      return SEARCH_STATUS_PTBR[status] || status;
    },
    showToast(msg, type = 'ok') {
      this.toast = msg;
      this.toastType = type;
      if (this.toastTimer) clearTimeout(this.toastTimer);
      this.toastTimer = setTimeout(() => {
        this.toast = '';
        this.toastTimer = null;
      }, 4500);
    },
    clearToast() {
      if (this.toastTimer) clearTimeout(this.toastTimer);
      this.toast = '';
    },
    async manualRefresh() {
      this.refreshing = true;
      try {
        await this.refreshAll();
        this.showToast('Dados atualizados.');
      } finally {
        this.refreshing = false;
      }
    },
    async refreshAll() {
      await Promise.all([
        this.fetchDashboard(),
        this.fetchJobs(),
        this.fetchSearchRuns(),
        this.fetchAccounts(),
        this.fetchSystemSecrets(),
        this.fetchProfile(),
      ]);
      this.lastUpdatedAt = new Date();
    },
    async fetchProfile() {
      const r = await fetch('/api/queries/profile');
      if (r.ok) {
        const data = await r.json();
        data.compensation = data.compensation || {
          clt_brl_min: null,
          clt_brl_max: null,
          pj_premium_over_clt_min: null,
          pj_premium_over_clt_max: null,
          usd_hourly_min: null,
          usd_hourly_max: null,
          notes: '',
        };
        data.career_timeline = data.career_timeline || {
          programming_since_year: 1999,
          dotnet_since_year: 2003,
          dotnet_exclusive_since_year: 2008,
          legacy_pre_2008: ['PowerBuilder', 'FoxPro', 'Visual Basic', 'Delphi', 'Clipper / xBase'],
        };
        data.years_experience = data.years_experience || {
          total_software_development: 27,
          software_architecture: 10,
          dotnet_csharp: 23,
          sql_server: 18,
          postgresql: 10,
          oracle: 2,
        };
        if (!this.profile) {
          this.profile = data;
          this.legacySkillsText = (data.career_timeline.legacy_pre_2008 || []).join(', ');
        }
      }
    },
    async saveProfile() {
      if (!this.profile) return;
      this.savingProfile = true;
      try {
        const payload = JSON.parse(JSON.stringify(this.profile));
        payload.career_timeline.legacy_pre_2008 = this.legacySkillsText
          .split(',')
          .map((s) => s.trim())
          .filter(Boolean);
        payload.compensation.clt_brl_avg = Math.round(
          ((payload.compensation.clt_brl_min || 0) + (payload.compensation.clt_brl_max || 0)) / 2
        );
        payload.compensation.pj_brl_min =
          (payload.compensation.clt_brl_min || 0) + (payload.compensation.pj_premium_over_clt_min || 0);
        payload.compensation.pj_brl_max =
          (payload.compensation.clt_brl_max || 0) + (payload.compensation.pj_premium_over_clt_max || 0);
        payload.salary_expectation_brl = payload.compensation.clt_brl_avg;
        payload.salary_expectation_usd_hour = Math.round(
          ((payload.compensation.usd_hourly_min || 0) + (payload.compensation.usd_hourly_max || 0)) / 2
        );

        const r = await fetch('/api/commands/profile', {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });
        const data = await r.json();
        if (r.ok && data.ok) {
          this.profile = payload;
          this.showToast('Perfil e pretensão salvos! Use "Revisar Pré-preenchidas" para atualizar vagas já processadas.');
        } else {
          this.showToast(data.error || 'Erro ao salvar perfil.', 'err');
        }
      } catch (e) {
        this.showToast('Falha de comunicação ao salvar perfil.', 'err');
      } finally {
        this.savingProfile = false;
      }
    },
    isAutoAccount(acc) {
      return (acc.notes || '').toLowerCase().includes('auto-cadastro');
    },
    askReprocessBulk() {
      this.$refs.reprocessDialog?.showModal();
    },
    closeReprocessDialog() {
      this.$refs.reprocessDialog?.close();
    },
    onReprocessDialogClose() {},
    async confirmReprocessBulk() {
      this.reprocessingBulk = true;
      try {
        const r = await fetch('/api/commands/jobs/reprocess-prefilled', { method: 'POST' });
        const data = await r.json();
        if (r.ok && data.ok) {
          this.showToast(`${data.requeued} vaga(s) recolocada(s) na fila para revisão com as regras atuais.`);
          this.closeReprocessDialog();
          await this.refreshAll();
        } else {
          this.showToast(data.error || 'Erro ao reprocessar vagas.', 'err');
        }
      } catch (e) {
        this.showToast('Falha de comunicação ao reprocessar vagas.', 'err');
      } finally {
        this.reprocessingBulk = false;
      }
    },
    async reprocessJob(jobId, fromModal = false) {
      this.reprocessingId = jobId;
      try {
        const r = await fetch(`/api/commands/jobs/${jobId}/reprocess`, { method: 'POST' });
        const data = await r.json();
        if (r.ok && data.ok) {
          this.showToast(`Vaga #${jobId} recolocada na fila para reanálise.`);
          if (fromModal) this.closeAuditDialog();
          await this.refreshAll();
        } else {
          this.showToast(data.error || 'Não foi possível reanalisar a vaga.', 'err');
        }
      } finally {
        this.reprocessingId = null;
      }
    },
    async fetchDashboard() {
      const r = await fetch('/api/queries/dashboard');
      if (r.ok) this.dashboard = await r.json();
    },
    async fetchJobs() {
      const r = await fetch(`/api/queries/jobs?status=${encodeURIComponent(this.statusFilter)}`);
      if (r.ok) this.jobs = await r.json();
    },
    async fetchSearchRuns() {
      const r = await fetch('/api/queries/search-runs');
      if (r.ok) this.searchRuns = await r.json();
    },
    async fetchAccounts() {
      const r = await fetch('/api/queries/accounts');
      if (r.ok) this.accounts = await r.json();
    },
    async fetchSystemSecrets() {
      const r = await fetch('/api/queries/secrets');
      if (r.ok) this.systemSecrets = await r.json();
    },
    jumpToJobs(status) {
      this.activeTab = 'jobs';
      this.setStatusFilter(status);
    },
    clearJobFilters() {
      this.searchQuery = '';
      this.setStatusFilter('ALL');
    },
    setStatusFilter(st) {
      this.statusFilter = st;
      this.fetchJobs();
    },
    openEditAccount(acc) {
      this.editAccount = {
        id: acc.id,
        domain: acc.domain,
        email: acc.email,
        password: '',
        notes: acc.notes || '',
      };
      this.$nextTick(() => this.$refs.editDialog?.showModal());
    },
    closeEditDialog() {
      this.$refs.editDialog?.close();
    },
    onEditDialogClose() {
      this.editAccount = null;
    },
    async updateAccount() {
      if (!this.editAccount) return;
      this.savingAccount = true;
      try {
        const id = this.editAccount.id;
        const r = await fetch(`/api/commands/accounts/${id}`, {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            domain: this.editAccount.domain,
            email: this.editAccount.email,
            password: this.editAccount.password || '',
            notes: this.editAccount.notes || '',
          }),
        });
        const data = await r.json();
        if (r.ok && data.ok) {
          this.showToast('Credencial atualizada com segurança.');
          this.closeEditDialog();
          await this.refreshAll();
        } else {
          this.showToast(data.error || 'Erro ao atualizar credencial.', 'err');
        }
      } catch (e) {
        this.showToast('Falha de comunicação ao atualizar credencial.', 'err');
      } finally {
        this.savingAccount = false;
      }
    },
    askDeleteAccount(acc) {
      this.deleteTarget = acc;
      this.$nextTick(() => this.$refs.deleteDialog?.showModal());
    },
    closeDeleteDialog() {
      this.$refs.deleteDialog?.close();
    },
    onDeleteDialogClose() {
      this.deleteTarget = null;
    },
    async confirmDeleteAccount() {
      if (!this.deleteTarget) return;
      this.deletingAccount = true;
      try {
        const r = await fetch(`/api/commands/accounts/${this.deleteTarget.id}`, {
          method: 'DELETE',
        });
        if (r.ok) {
          this.showToast('Credencial removida do cofre.');
          this.closeDeleteDialog();
          await this.refreshAll();
        } else {
          this.showToast('Erro ao remover credencial.', 'err');
        }
      } catch (e) {
        this.showToast('Falha de comunicação ao remover credencial.', 'err');
      } finally {
        this.deletingAccount = false;
      }
    },
    async revealSystemSecret(key) {
      if (this.revealedSecrets[key]) {
        delete this.revealedSecrets[key];
        return;
      }
      const r = await fetch(`/api/queries/secrets/${encodeURIComponent(key)}/reveal`);
      if (r.ok) {
        const data = await r.json();
        this.revealedSecrets[key] = data.value;
      } else {
        this.showToast('Erro ao descriptografar segredo.', 'err');
      }
    },
    openEditSecret(sec) {
      this.secretForm = {
        secret_key: sec.secret_key,
        value: '',
        description: sec.description || '',
      };
      this.showToast(`Preencha o novo valor para "${sec.secret_key}" abaixo.`);
    },
    async saveSystemSecret() {
      this.savingSecret = true;
      try {
        const r = await fetch('/api/commands/secrets', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(this.secretForm),
        });
        const data = await r.json();
        if (r.ok && data.ok) {
          this.showToast('Segredo criptografado e salvo no banco.');
          this.secretForm = { secret_key: '', value: '', description: '' };
          await this.fetchSystemSecrets();
        } else {
          this.showToast(data.error || 'Erro ao salvar segredo.', 'err');
        }
      } catch (e) {
        this.showToast('Falha de comunicação ao salvar segredo.', 'err');
      } finally {
        this.savingSecret = false;
      }
    },
    async runScanNow() {
      this.scanning = true;
      try {
        const r = await fetch('/api/commands/scan', { method: 'POST' });
        const data = await r.json();
        if (r.ok && data.ok) {
          this.showToast(
            `Varredura concluída: ${data.result.total_new_jobs} novas vagas salvas.`
          );
          await this.refreshAll();
        } else {
          this.showToast(data.error || 'Erro ao executar varredura.', 'err');
        }
      } catch (e) {
        this.showToast('Falha ao conectar ao motor Rust.', 'err');
      } finally {
        this.scanning = false;
      }
    },
    async completeJob(jobId) {
      this.completingId = jobId;
      try {
        const r = await fetch(`/api/commands/jobs/${jobId}/complete`, { method: 'POST' });
        if (r.ok) {
          this.showToast(`Vaga #${jobId} marcada como Candidatada.`);
          await this.refreshAll();
        } else {
          this.showToast('Erro ao concluir candidatura.', 'err');
        }
      } finally {
        this.completingId = null;
      }
    },
    async revealPassword(accountId) {
      if (this.revealedPasswords[accountId]) {
        delete this.revealedPasswords[accountId];
        return;
      }
      const r = await fetch(`/api/queries/accounts/${accountId}/reveal`);
      if (r.ok) {
        const data = await r.json();
        this.revealedPasswords[accountId] = data.password;
      } else {
        this.showToast('Não foi possível descriptografar a senha.', 'err');
      }
    },
    async copySecret(val, label = 'Valor') {
      try {
        await navigator.clipboard.writeText(val);
        this.showToast(`${label} copiado para a área de transferência.`);
      } catch (e) {
        this.showToast('Não foi possível copiar para a área de transferência.', 'err');
      }
    },
    async saveManualAccount() {
      this.savingAccount = true;
      try {
        const r = await fetch('/api/commands/accounts', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(this.newAccount),
        });
        const data = await r.json();
        if (r.ok && data.ok) {
          this.showToast('Credencial criptografada e salva no cofre.');
          this.newAccount = { domain: '', email: '', password: '', notes: '' };
          this.activeTab = 'accounts';
          await this.refreshAll();
        } else {
          this.showToast(data.error || 'Erro ao salvar credencial.', 'err');
        }
      } catch (e) {
        this.showToast('Falha de comunicação ao salvar credencial.', 'err');
      } finally {
        this.savingAccount = false;
      }
    },
    openAudit(job) {
      this.auditJob = job;
      this.showRawJson = false;
      this.$nextTick(() => this.$refs.auditDialog?.showModal());
    },
    closeAuditDialog() {
      this.$refs.auditDialog?.close();
    },
    onAuditDialogClose() {
      this.auditJob = null;
    },
    hasScreeningAnswers(answers) {
      return answers && typeof answers === 'object' && Object.keys(answers).length > 0;
    },
    scoreClass(score) {
      if (score >= 75) return 'score-high';
      if (score >= 50) return 'score-mid';
      return 'score-low';
    },
    formatDate(iso) {
      return new Date(iso).toLocaleString('pt-BR');
    },
  },
}).mount('#app');
