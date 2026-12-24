// Loaded after the market's own Vue and Element UI, before its app starts.
(function () {
    Vue.component('nr-storage-picker', {
        data: function () {
            return {
                current: '', ready: false, disks: [], selected: '',
                visible: false, loading: false, saving: false, problem: '', notice: ''
            };
        },
        computed: {
            active: function () {
                return this.disks.find(function (item) { return item.active; });
            },
            chosen: function () {
                var id = this.selected;
                return this.disks.find(function (item) {
                    return item.id === id && item.selectable && !item.active;
                });
            },
            percent: function () {
                if (!this.active || !this.active.total) return 0;
                return Math.max(0, Math.min(100, Math.round(100 * (1 - this.active.free / this.active.total))));
            },
            external: function () {
                return this.current.indexOf('/etc/disk/') === 0;
            },
            status: function () {
                if (this.loading && !this.current) return '正在读取分区…';
                if (this.problem) return '请查看分区状态';
                if (!this.ready && this.external) return '请挂载原数据分区';
                return '扩展存储空间未启用';
            }
        },
        mounted: function () { this.refresh(); },
        methods: {
            size: function (kib) {
                var unit = 0, units = ['KiB', 'MiB', 'GiB', 'TiB'];
                while (kib >= 1024 && unit < units.length - 1) { kib /= 1024; unit++; }
                return Number(kib.toFixed(1)) + ' ' + units[unit];
            },
            open: function () {
                this.notice = '';
                this.visible = true;
                this.refresh();
                this.$nextTick(function () { this.$refs.panel.focus(); });
            },
            close: function () {
                if (this.saving) return;
                this.visible = false;
                this.selected = '';
                this.$nextTick(function () { this.$refs.open.focus(); });
            },
            refresh: function () {
                if (this.saving || this.loading) return;
                var vm = this;
                vm.loading = true;
                vm.selected = '';
                vm.problem = '';
                var fail = function (response) {
                    vm.loading = false;
                    vm.ready = false;
                    vm.disks = [];
                    vm.problem = (response && response.ErrMsg) || '无法读取分区，请检查磁盘管理后刷新。';
                };
                AjaxPost('/Action/call', {
                    func_name: 'plugin_nr_storage_move', action: 'show', param: {TYPE: 'data'}
                }, function (response) {
                    var data = response && response.Data && response.Data.storage;
                    if (!data || response.Result % 10000 !== 0 || !Array.isArray(data.disks)) return fail(response);
                    vm.current = data.current || '';
                    vm.ready = data.ready === true;
                    vm.disks = data.disks;
                    vm.loading = false;
                    if (!vm.ready) vm.problem = data.reason || '无法确认当前插件目录，请先检查原分区和插件配置。';
                }, fail);
            },
            apply: function () {
                if (!this.ready || this.loading || this.saving || !this.chosen) return;
                var vm = this;
                vm.saving = true;
                vm.problem = '';
                function fail(message) {
                    vm.saving = false;
                    vm.ready = false;
                    vm.selected = '';
                    vm.problem = message || '切换未完成，请刷新分区列表后检查当前目录。';
                }
                var req = AjaxPost('/Action/call', {
                    func_name: 'plugin_nr_storage_move', action: 'save',
                    param: {disk_id: vm.chosen.id, confirm_move: 'yes'}
                }, function (response) {
                    if (!response || response.Result % 10000 !== 0) return fail(response && response.ErrMsg);
                    vm.saving = false;
                    vm.close();
                    vm.notice = '已切换扩展存储分区';
                    vm.refresh();
                    vm.$emit('changed');
                }, function () {
                    fail('尚未收到切换结果，请勿重复提交。请稍后刷新并核对当前目录。');
                });
                if (req) req.timeout = 300000;
            }
        },
        template: `
        <div class="nr-storage">
            <el-progress type="circle" :width="100" :stroke-width="8" :percentage="percent" :show-text="!!active"></el-progress>
            <div class="nr-summary">
                <b>扩展存储空间</b>
                <div v-if="active">
                    <div>总存储空间: {{size(active.total)}}</div>
                    <div>剩余存储空间: {{size(active.free)}}</div>
                    <div class="nr-volume">{{active.label}} · {{active.path}}</div>
                </div>
                <div v-else class="nr-volume">{{status}}</div>
                <button type="button" class="nr-open" ref="open" @click="open">{{external ? '更换分区' : '点击这里设置'}}</button>
                <div v-if="notice && !problem" class="nr-notice" role="status">{{notice}}</div>
            </div>
            <div v-if="visible" class="nr-mask" @keydown.esc="close" @click.self="close">
                <section class="nr-dialog" role="dialog" aria-modal="true" aria-label="设置扩展存储空间" tabindex="-1" ref="panel">
                    <header>
                        <strong>设置扩展存储空间</strong>
                        <button type="button" :disabled="saving || loading" @click="refresh" class="nr-refresh">刷新分区</button>
                    </header>
                    <div class="nr-content">
                        <div class="nr-path">当前安装包目录 <code>{{current || '读取中'}}</code></div>
                        <div v-if="problem" class="nr-error" role="alert">{{problem}}</div>
                        <div v-if="loading" class="nr-empty">正在读取分区…</div>
                        <div v-else-if="!disks.length && !problem" class="nr-empty">未检测到数据分区，请在磁盘管理中挂载可写分区后刷新。</div>
                        <div v-else role="radiogroup" aria-label="选择目标分区">
                            <label v-for="disk in disks" :key="disk.id" class="nr-row"
                                   :class="{'nr-selected': selected === disk.id, 'nr-disabled': !ready || !disk.selectable || disk.active}">
                                <input type="radio" name="nr-partition" v-model="selected" :value="disk.id"
                                    :disabled="saving || !ready || !disk.selectable || disk.active">
                                <span class="nr-disk"><b>{{disk.label}}</b><small>{{disk.path}}</small></span>
                                <span class="nr-free">
                                    <span v-if="disk.total">可用 {{size(disk.free)}} / {{size(disk.total)}}</span>
                                    <small v-if="disk.active || disk.reason">{{disk.active ? '当前分区' : disk.reason}}</small>
                                </span>
                            </label>
                        </div>
                        <div v-if="chosen" class="nr-path nr-dest">目标目录 <code>{{chosen.path}}/ik-plugin-dir</code></div>
                        <div class="nr-hint">切换时会迁移已有安装包，后续安装包也会保存到所选分区。请先备份并停止 AList，保持数据盘在线。</div>
                    </div>
                    <footer>
                        <button type="button" class="nr-cancel" :disabled="saving" @click="close">取消</button>
                        <button type="button" class="nr-confirm" :disabled="saving || loading || !ready || !chosen" @click="apply">{{saving ? '正在迁移并校验…' : '确认切换'}}</button>
                    </footer>
                </section>
            </div>
        </div>`
    });
})();
