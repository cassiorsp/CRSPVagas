const { createApp } = Vue;

createApp({
  data() {
    return {
      activeTab: 'jobs',
      statusFilter: 'ALL',
      statusOptions: ['ALL', 'NEW', 'READY', 'NEEDS_REVIEW', 'APPLIED', 'DISCARDED', 'ERROR'],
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
      secretForm: {
        secret_key: '',
        value: '',
        description: '',
      },
      auditJob: null,
      scanning: false,
      toast: '',
      toastType: 'ok',
      newAccount: {
        domain: '',
        email: '',
        password: '',
        notes: '',
      },
    };
  },
  mounted() {
    this.refreshAll();
    setInterval(() => this.refreshAll(), 15000);
  },
  methods: {
    showToast(msg, type = 'ok') {
      this.toast = msg;
      this.toastType = type;
      setTimeout(() => {
        this.toast = '';
      }, 4500);
    },
    async refreshAll() {
      await Promise.all([
        this.fetchDashboard(),
        this.fetchJobs(),
        this.fetchSearchRuns(),
        this.fetchAccounts(),
        this.fetchSystemSecrets(),
      ]);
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
    openEditAccount(acc) {
      this.editAccount = {
        id: acc.id,
        domain: acc.domain,
        email: acc.email,
        password: '',
        notes: acc.notes || '',
      };
    },
    async updateAccount() {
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
        this.editAccount = null;
        await this.refreshAll();
      } else {
        this.showToast(data.error || 'Erro ao atualizar credencial.', 'err');
      }
    },
    async deleteAccount(accountId) {
      const r = await fetch(`/api/commands/accounts/${accountId}`, { method: 'DELETE' });
      if (r.ok) {
        this.showToast('Credencial removida do cofre.');
        await this.refreshAll();
      } else {
        this.showToast('Erro ao remover credencial.', 'err');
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
    },
    async saveSystemSecret() {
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
    },
    setStatusFilter(st) {
      this.statusFilter = st;
      this.fetchJobs();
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
          this.showToast(data.error || 'Erro na varredura.', 'err');
        }
      } catch (e) {
        this.showToast('Falha ao conectar na API Rust.', 'err');
      } finally {
        this.scanning = false;
      }
    },
    async completeJob(jobId) {
      const r = await fetch(`/api/commands/jobs/${jobId}/complete`, { method: 'POST' });
      if (r.ok) {
        this.showToast(`Vaga #${jobId} marcada como APPLIED.`);
        await this.refreshAll();
      } else {
        this.showToast('Erro ao concluir candidatura.', 'err');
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
    async copySecret(val) {
      await navigator.clipboard.writeText(val);
      this.showToast('Senha copiada para a área de transferência.');
    },
    async saveManualAccount() {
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
    },
    openAudit(job) {
      this.auditJob = job;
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
