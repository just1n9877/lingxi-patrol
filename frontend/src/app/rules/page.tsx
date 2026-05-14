'use client';

import { useEffect, useMemo, useRef, useState } from 'react';
import type { ChangeEvent, DragEvent, KeyboardEvent, MouseEvent, PointerEvent } from 'react';
import useSWR from 'swr';
import { Camera, Check, Edit, ImageIcon, Loader2, Map, Move, Plus, RefreshCw, Route, Shield, Target, Trash2, Undo2, Upload, X } from 'lucide-react';
import { Header, Sidebar } from '@/components/Sidebar';
import {
  createSceneRule,
  deleteSceneRule,
  fetchCameras,
  fetchCameraSnapshot,
  fetchSceneRules,
  updateSceneRule,
  uploadReferenceImage,
  type ApiCamera,
  type SceneRule,
} from '@/lib/api';

const ruleTypes = [
  { value: 'area', label: '区域禁区', icon: Shield, hint: '用多边形标出仓库、机房等区域' },
  { value: 'line_crossing', label: '边界/越线', icon: Route, hint: '画一条警戒线，检测跨越瞬间' },
  { value: 'door', label: '门/入口', icon: Map, hint: '标记门口，检测接近、停留和禁止方向进入' },
  { value: 'direction', label: '方向规则', icon: Route, hint: '设置通道允许方向' },
  { value: 'object_proximity', label: '敏感点靠近', icon: Target, hint: '标记配电箱、服务器柜等点位' },
] as const;

const defaultGeometry: Record<string, Record<string, unknown>> = {
  area: { points: [[0.2, 0.2], [0.8, 0.2], [0.8, 0.8], [0.2, 0.8]] },
  line_crossing: { points: [[0.2, 0.5], [0.8, 0.5]] },
  door: { points: [[0.4, 0.35], [0.6, 0.35], [0.6, 0.65], [0.4, 0.65]], forbidden_direction: 'outside_to_inside' },
  direction: { allowed_direction: 'left_to_right', points: [[0.2, 0.5], [0.8, 0.5]] },
  object_proximity: { point: [0.5, 0.5], radius: 0.05 },
};

const directionOptions = [
  { value: '', label: '不限制方向' },
  { value: 'left_to_right', label: '从左到右' },
  { value: 'right_to_left', label: '从右到左' },
  { value: 'top_to_bottom', label: '从上到下' },
  { value: 'bottom_to_top', label: '从下到上' },
  { value: 'outside_to_inside', label: '由外向内' },
  { value: 'inside_to_outside', label: '由内向外' },
];

function parseGeometry(value: string): Record<string, unknown> {
  try {
    const parsed = JSON.parse(value);
    return parsed && typeof parsed === 'object' && !Array.isArray(parsed) ? parsed : {};
  } catch {
    return {};
  }
}

function pointPairs(value: unknown): [number, number][] {
  if (!Array.isArray(value)) return [];
  return value
    .filter((point): point is [number, number] => (
      Array.isArray(point) &&
      point.length >= 2 &&
      typeof point[0] === 'number' &&
      typeof point[1] === 'number'
    ))
    .map(([x, y]) => [Math.min(Math.max(x, 0), 1), Math.min(Math.max(y, 0), 1)]);
}

function clamp01(value: number): number {
  return Math.min(Math.max(Number(value.toFixed(3)), 0), 1);
}

function clampRadius(value: number): number {
  if (!Number.isFinite(value)) return 0.05;
  return Math.min(Math.max(Number(value.toFixed(3)), 0.01), 0.25);
}

function geometryToText(value: Record<string, unknown>): string {
  return JSON.stringify(value, null, 2);
}

function rulesFetcher() {
  return fetchSceneRules();
}

function camerasFetcher() {
  return fetchCameras();
}

export default function RulesPage() {
  const { data: rules, isLoading, error: loadError, mutate } = useSWR<SceneRule[]>('scene-rules', rulesFetcher);
  const { data: cameras } = useSWR<ApiCamera[]>('rule-cameras', camerasFetcher);
  const [showModal, setShowModal] = useState(false);
  const [editingRule, setEditingRule] = useState<SceneRule | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState({
    camera_id: '',
    name: '',
    rule_type: 'area',
    risk_level: 3,
    dwell_threshold_sec: 8,
    allowed_direction: '',
    geometry: JSON.stringify(defaultGeometry.area, null, 2),
  });
  const fileInputRef = useRef<HTMLInputElement>(null);
  const canvasRef = useRef<SVGSVGElement>(null);
  const [backgroundImage, setBackgroundImage] = useState<string | null>(null);
  const [backgroundLoading, setBackgroundLoading] = useState(false);
  const [backgroundError, setBackgroundError] = useState<string | null>(null);
  const [backgroundNotice, setBackgroundNotice] = useState<string | null>(null);
  const [fitMode, setFitMode] = useState<'cover' | 'contain'>('cover');
  const [isDragOver, setIsDragOver] = useState(false);
  const [selectedPointIndex, setSelectedPointIndex] = useState<number | null>(null);
  const [draggingPointIndex, setDraggingPointIndex] = useState<number | null>(null);
  const [hoverPointIndex, setHoverPointIndex] = useState<number | null>(null);
  const [undoStack, setUndoStack] = useState<string[]>([]);
  const [redoStack, setRedoStack] = useState<string[]>([]);

  const geometry = useMemo(() => parseGeometry(form.geometry), [form.geometry]);
  const geometryPoints = useMemo(() => pointPairs(geometry.points), [geometry]);
  const sensitivePoint = useMemo(() => pointPairs([geometry.point])[0] ?? [0.5, 0.5], [geometry]);
  const sensitiveRadius = useMemo(() => clampRadius(typeof geometry.radius === 'number' ? geometry.radius : 0.05), [geometry]);
  const activePoints = form.rule_type === 'object_proximity' ? [sensitivePoint] : geometryPoints;

  useEffect(() => {
    return () => {
      if (backgroundImage?.startsWith('blob:')) {
        URL.revokeObjectURL(backgroundImage);
      }
    };
  }, [backgroundImage]);

  const stats = useMemo(() => {
    const rows = rules ?? [];
    return {
      total: rows.length,
      enabled: rows.filter((r) => r.is_enabled).length,
      high: rows.filter((r) => r.risk_level >= 4).length,
    };
  }, [rules]);

  function selectType(ruleType: string) {
    const nextGeometry = geometryToText(defaultGeometry[ruleType] ?? {});
    setForm((prev) => ({
      ...prev,
      rule_type: ruleType,
      geometry: nextGeometry,
      allowed_direction: ruleType === 'direction' ? 'left_to_right' : '',
    }));
    setSelectedPointIndex(null);
    setUndoStack([]);
    setRedoStack([]);
  }

  function setGeometry(next: Record<string, unknown>, trackHistory = true) {
    if (trackHistory) {
      setUndoStack((prev) => [...prev, form.geometry].slice(-30));
      setRedoStack([]);
    }
    setForm((prev) => ({ ...prev, geometry: geometryToText(next) }));
  }

  function pointFromPointer(event: Pick<PointerEvent<SVGSVGElement>, 'clientX' | 'clientY'> | MouseEvent<SVGSVGElement>): [number, number] | null {
    const rect = canvasRef.current?.getBoundingClientRect();
    if (!rect || rect.width <= 0 || rect.height <= 0) return null;
    return [
      clamp01((event.clientX - rect.left) / rect.width),
      clamp01((event.clientY - rect.top) / rect.height),
    ];
  }

  function updatePoint(index: number, point: [number, number], trackHistory = true) {
    if (form.rule_type === 'object_proximity') {
      setGeometry({ ...geometry, point }, trackHistory);
      return;
    }
    const nextPoints = geometryPoints.map((item, i) => (i === index ? point : item));
    setGeometry({ ...geometry, points: nextPoints }, trackHistory);
  }

  function updateSensitiveRadius(radius: number) {
    setGeometry({ ...geometry, radius: clampRadius(radius) });
  }

  function deletePoint(index: number) {
    if (form.rule_type === 'object_proximity') {
      setGeometry({ ...geometry, point: [0.5, 0.5] });
      setSelectedPointIndex(null);
      return;
    }
    setGeometry({ ...geometry, points: geometryPoints.filter((_, i) => i !== index) });
    setSelectedPointIndex(null);
  }

  function undoGeometry() {
    const previous = undoStack.at(-1);
    if (!previous) return;
    setUndoStack((prev) => prev.slice(0, -1));
    setRedoStack((prev) => [...prev, form.geometry].slice(-30));
    setForm((prev) => ({ ...prev, geometry: previous }));
    setSelectedPointIndex(null);
  }

  function redoGeometry() {
    const next = redoStack.at(-1);
    if (!next) return;
    setRedoStack((prev) => prev.slice(0, -1));
    setUndoStack((prev) => [...prev, form.geometry].slice(-30));
    setForm((prev) => ({ ...prev, geometry: next }));
    setSelectedPointIndex(null);
  }

  function handleCanvasClick(event: MouseEvent<SVGSVGElement>) {
    if ((event.target as Element).closest('[data-rule-point]')) return;
    const point = pointFromPointer(event);
    if (!point) return;

    if (form.rule_type === 'object_proximity') {
      setGeometry({ ...geometry, point });
      setSelectedPointIndex(0);
      return;
    }

    const maxPoints = form.rule_type === 'line_crossing' || form.rule_type === 'direction' ? 2 : 8;
    const nextPoints = [...geometryPoints, point].slice(-maxPoints);
    setGeometry({ ...geometry, points: nextPoints });
    setSelectedPointIndex(nextPoints.length - 1);
  }

  function clearGeometry() {
    setGeometry(defaultGeometry[form.rule_type] ?? {});
    setSelectedPointIndex(null);
  }

  async function loadSnapshot(cameraId: string) {
    if (!cameraId) return;
    setBackgroundLoading(true);
    setBackgroundError(null);
    setBackgroundNotice(null);
    try {
      const url = await fetchCameraSnapshot(Number(cameraId));
      setBackgroundImage(url);
    } catch (e) {
      setBackgroundError(e instanceof Error ? e.message : '获取画面失败，请上传参考图片');
    } finally {
      setBackgroundLoading(false);
    }
  }

  function handleCameraChange(cameraId: string) {
    const hasCustomGeometry = form.geometry !== geometryToText(defaultGeometry[form.rule_type] ?? {});
    if (cameraId !== form.camera_id && hasCustomGeometry) {
      const confirmed = window.confirm('切换摄像头将清空当前绘制区域，是否继续？');
      if (!confirmed) return;
      setGeometry(defaultGeometry[form.rule_type] ?? {});
    }
    setForm((prev) => ({ ...prev, camera_id: cameraId }));
    setSelectedPointIndex(null);
    if (cameraId) {
      void loadSnapshot(cameraId);
    } else {
      setBackgroundImage(null);
      setBackgroundError(null);
      setBackgroundNotice(null);
    }
  }

  async function handleReferenceFile(file: File) {
    const lower = file.name.toLowerCase();
    if (!lower.endsWith('.jpg') && !lower.endsWith('.jpeg') && !lower.endsWith('.png')) {
      setBackgroundError('仅支持 JPG/PNG 格式图片');
      return;
    }
    if (file.size > 2 * 1024 * 1024) {
      setBackgroundError('图片大小不能超过 2MB');
      return;
    }

    const url = await uploadReferenceImage(file);
    setBackgroundImage(url);
    setBackgroundError(null);
    setBackgroundNotice(activePoints.length > 0 ? '已保留当前绘制坐标，背景变化后可能需要微调。' : null);

    const image = new Image();
    image.onload = () => {
      if (image.width < 1280 || image.height < 720) {
        setBackgroundNotice('图片分辨率较低，可能影响标注精度。');
      } else if (Math.abs(image.width / image.height - 16 / 9) > 0.05) {
        setBackgroundNotice('非 16:9 图片将按当前显示模式处理。');
      }
    };
    image.src = url;
  }

  function handleFileInput(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (file) void handleReferenceFile(file);
    event.target.value = '';
  }

  function handleDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setIsDragOver(false);
    const file = event.dataTransfer.files?.[0];
    if (file) void handleReferenceFile(file);
  }

  function handlePointPointerDown(event: PointerEvent<SVGGElement>, index: number) {
    event.preventDefault();
    event.stopPropagation();
    setSelectedPointIndex(index);
    setDraggingPointIndex(index);
    setUndoStack((prev) => [...prev, form.geometry].slice(-30));
    setRedoStack([]);
    canvasRef.current?.setPointerCapture(event.pointerId);
  }

  function handleCanvasPointerMove(event: PointerEvent<SVGSVGElement>) {
    if (draggingPointIndex === null) return;
    const point = pointFromPointer(event);
    if (!point) return;
    updatePoint(draggingPointIndex, point, false);
  }

  function handleCanvasPointerUp(event: PointerEvent<SVGSVGElement>) {
    if (draggingPointIndex === null) return;
    setDraggingPointIndex(null);
    if (canvasRef.current?.hasPointerCapture(event.pointerId)) {
      canvasRef.current.releasePointerCapture(event.pointerId);
    }
  }

  function handleCanvasKeyDown(event: KeyboardEvent<SVGSVGElement>) {
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'z') {
      event.preventDefault();
      undoGeometry();
      return;
    }
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'y') {
      event.preventDefault();
      redoGeometry();
      return;
    }
    if (selectedPointIndex === null) return;
    if (event.key === 'Delete' || event.key === 'Backspace') {
      event.preventDefault();
      deletePoint(selectedPointIndex);
      return;
    }
    const point = activePoints[selectedPointIndex];
    if (!point || !canvasRef.current) return;
    const rect = canvasRef.current.getBoundingClientRect();
    const dx = 1 / Math.max(rect.width, 1);
    const dy = 1 / Math.max(rect.height, 1);
    const delta: Record<string, [number, number]> = {
      ArrowLeft: [-dx, 0],
      ArrowRight: [dx, 0],
      ArrowUp: [0, -dy],
      ArrowDown: [0, dy],
    };
    const move = delta[event.key];
    if (!move) return;
    event.preventDefault();
    updatePoint(selectedPointIndex, [clamp01(point[0] + move[0]), clamp01(point[1] + move[1])]);
  }

  function resetForm() {
    setEditingRule(null);
    setForm({
      camera_id: '',
      name: '',
      rule_type: 'area',
      risk_level: 3,
      dwell_threshold_sec: 8,
      allowed_direction: '',
      geometry: JSON.stringify(defaultGeometry.area, null, 2),
    });
    setError(null);
    setBackgroundImage(null);
    setBackgroundLoading(false);
    setBackgroundError(null);
    setBackgroundNotice(null);
    setSelectedPointIndex(null);
    setDraggingPointIndex(null);
    setUndoStack([]);
    setRedoStack([]);
  }

  function openCreate() {
    resetForm();
    setShowModal(true);
  }

  function openEdit(rule: SceneRule) {
    setEditingRule(rule);
    setForm({
      camera_id: rule.camera_id != null ? String(rule.camera_id) : '',
      name: rule.name,
      rule_type: rule.rule_type,
      risk_level: rule.risk_level,
      dwell_threshold_sec: rule.dwell_threshold_sec,
      allowed_direction: rule.allowed_direction ?? '',
      geometry: JSON.stringify(rule.geometry ?? {}, null, 2),
    });
    setError(null);
    setShowModal(true);
    if (rule.camera_id != null) {
      void loadSnapshot(String(rule.camera_id));
    }
  }

  async function saveRule() {
    setSaving(true);
    setError(null);
    try {
      const geometry = JSON.parse(form.geometry) as Record<string, unknown>;
      const payload = {
        camera_id: form.camera_id ? Number(form.camera_id) : null,
        name: form.name,
        rule_type: form.rule_type,
        geometry,
        risk_level: form.risk_level,
        is_enabled: true,
        schedule_json: { authorized_windows: [{ start: '06:00', end: '22:00' }] },
        allowed_direction: form.allowed_direction || null,
        dwell_threshold_sec: form.dwell_threshold_sec,
        config_json: { created_from: 'frontend_rules_page' },
      };
      if (editingRule) {
        await updateSceneRule(editingRule.id, payload);
      } else {
        await createSceneRule(payload);
      }
      setShowModal(false);
      resetForm();
      await mutate();
    } catch (e) {
      setError(e instanceof Error ? e.message : '保存失败');
    } finally {
      setSaving(false);
    }
  }

  async function toggleRule(rule: SceneRule) {
    setError(null);
    try {
      await updateSceneRule(rule.id, { is_enabled: !rule.is_enabled });
      await mutate();
    } catch (e) {
      setError(e instanceof Error ? e.message : '更新失败');
    }
  }

  async function removeRule(rule: SceneRule) {
    if (!window.confirm(`确定删除规则「${rule.name}」吗？`)) return;
    setError(null);
    try {
      await deleteSceneRule(rule.id);
      await mutate();
    } catch (e) {
      setError(e instanceof Error ? e.message : '删除失败');
    }
  }

  return (
    <Sidebar currentPath="/rules">
      <Header
        title="场景规则设置"
        subtitle="让系统知道哪些区域、边界、入口、方向和设备属于受控对象"
        statusBadge={
          <div className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-cyan-500/10 border border-cyan-500/30">
            <Shield className="w-4 h-4 text-cyan-400" />
            <span className="text-cyan-400 text-sm font-medium">{stats.enabled} 条启用</span>
          </div>
        }
      >
        <button
          type="button"
          onClick={openCreate}
          className="flex items-center gap-2 px-4 py-2 rounded-xl bg-cyan-500 text-white text-sm font-medium hover:bg-cyan-400 transition-colors"
        >
          <Plus className="w-4 h-4" />
          新建规则
        </button>
      </Header>

      <div className="flex-1 p-6 overflow-y-auto">
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 mb-6">
          <div className="dashboard-card rounded-2xl p-4">
            <p className="text-sm text-slate-400">规则总数</p>
            <p className="text-2xl font-bold text-white">{stats.total}</p>
          </div>
          <div className="dashboard-card rounded-2xl p-4">
            <p className="text-sm text-slate-400">启用规则</p>
            <p className="text-2xl font-bold text-emerald-300">{stats.enabled}</p>
          </div>
          <div className="dashboard-card rounded-2xl p-4">
            <p className="text-sm text-slate-400">高风险规则</p>
            <p className="text-2xl font-bold text-red-300">{stats.high}</p>
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-5 gap-4 mb-6">
          {ruleTypes.map((type) => (
            <div key={type.value} className="dashboard-card rounded-2xl p-4 border border-cyan-500/10">
              <type.icon className="w-6 h-6 text-cyan-400 mb-3" />
              <h3 className="text-white font-medium mb-1">{type.label}</h3>
              <p className="text-xs text-slate-500 leading-relaxed">{type.hint}</p>
            </div>
          ))}
        </div>

        {isLoading && (
          <div className="flex items-center gap-2 text-slate-400">
            <Loader2 className="w-5 h-5 animate-spin" />
            加载规则…
          </div>
        )}
        {loadError && (
          <div className="mb-4 p-4 rounded-xl bg-red-500/10 border border-red-500/30 text-red-300 text-sm">
            规则加载失败：{loadError instanceof Error ? loadError.message : String(loadError)}
          </div>
        )}
        {error && <p className="mb-4 text-sm text-red-400">{error}</p>}

        <div className="space-y-3">
          {(rules ?? []).map((rule) => (
            <div key={rule.id} className="dashboard-card rounded-2xl p-4">
              <div className="flex items-start justify-between gap-4">
                <div>
                  <div className="flex items-center gap-2 mb-1">
                    <h3 className="text-white font-medium">{rule.name}</h3>
                    <span className="px-2 py-0.5 rounded-full text-xs bg-cyan-500/10 text-cyan-300 border border-cyan-500/20">
                      {rule.rule_type}
                    </span>
                    <span className="px-2 py-0.5 rounded-full text-xs bg-amber-500/10 text-amber-300 border border-amber-500/20">
                      风险 {rule.risk_level}
                    </span>
                  </div>
                  <p className="text-sm text-slate-400">
                    摄像头 {rule.camera_id ?? '离线任务默认'} · 停留阈值 {rule.dwell_threshold_sec}s ·
                    {rule.is_enabled ? ' 已启用' : ' 已停用'}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <button type="button" onClick={() => toggleRule(rule)} className="px-3 py-1.5 rounded-lg bg-slate-700 text-slate-200 text-xs">
                    {rule.is_enabled ? '停用' : '启用'}
                  </button>
                  <button type="button" onClick={() => openEdit(rule)} className="p-2 rounded-lg bg-slate-800/80 hover:bg-slate-700">
                    <Edit className="w-4 h-4 text-cyan-300" />
                  </button>
                  <button type="button" onClick={() => removeRule(rule)} className="p-2 rounded-lg bg-red-500/10 hover:bg-red-500/20">
                    <Trash2 className="w-4 h-4 text-red-300" />
                  </button>
                  <Camera className="w-5 h-5 text-slate-500" />
                </div>
              </div>
            </div>
          ))}
          {!isLoading && !(rules ?? []).length && (
            <div className="dashboard-card rounded-2xl p-12 text-center text-slate-500">
              暂无规则。可以先新建区域、越线、门/入口、方向或敏感点规则。
            </div>
          )}
        </div>
      </div>

      {showModal && (
        <div className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center z-50 p-4" onClick={() => setShowModal(false)}>
          <div className="dashboard-card rounded-2xl p-6 max-w-5xl w-full max-h-[92vh] overflow-y-auto" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between mb-6">
              <h3 className="text-lg font-bold text-white">{editingRule ? '编辑场景规则' : '新建场景规则'}</h3>
              <button type="button" onClick={() => { setShowModal(false); resetForm(); }} className="p-2 rounded-lg hover:bg-slate-700/50">
                <X className="w-5 h-5 text-slate-400" />
              </button>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <label className="space-y-1">
                <span className="text-xs text-slate-400">规则名称（必填，例：东门越线检测）</span>
                <input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="请输入规则名称" className="w-full px-4 py-2.5 rounded-xl bg-slate-800/50 border border-slate-700/50 text-white text-sm" />
              </label>
              <label className="space-y-1">
                <span className="text-xs text-slate-400">绑定摄像头（不选则用于离线视频任务）</span>
                <select value={form.camera_id} onChange={(e) => handleCameraChange(e.target.value)} className="w-full px-4 py-2.5 rounded-xl bg-slate-800/50 border border-slate-700/50 text-white text-sm">
                  <option value="">离线任务默认/不绑定摄像头</option>
                  {(cameras ?? []).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                </select>
              </label>
              <label className="space-y-1">
                <span className="text-xs text-slate-400">规则类型</span>
                <select value={form.rule_type} onChange={(e) => selectType(e.target.value)} className="w-full px-4 py-2.5 rounded-xl bg-slate-800/50 border border-slate-700/50 text-white text-sm">
                  {ruleTypes.map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}
                </select>
              </label>
              <label className="space-y-1">
                <span className="text-xs text-slate-400">风险等级（1 低 - 5 高，影响告警颜色和处置优先级）</span>
                <input type="number" min={1} max={5} value={form.risk_level} onChange={(e) => setForm({ ...form, risk_level: Number(e.target.value) })} className="w-full px-4 py-2.5 rounded-xl bg-slate-800/50 border border-slate-700/50 text-white text-sm" />
              </label>
              <label className="space-y-1">
                <span className="text-xs text-slate-400">停留阈值（秒，超过后才认为触发）</span>
                <input type="number" min={1} value={form.dwell_threshold_sec} onChange={(e) => setForm({ ...form, dwell_threshold_sec: Number(e.target.value) })} placeholder="例：8" className="w-full px-4 py-2.5 rounded-xl bg-slate-800/50 border border-slate-700/50 text-white text-sm" />
              </label>
              <label className="space-y-1">
                <span className="text-xs text-slate-400">允许方向（方向/门口规则可选）</span>
                <select value={form.allowed_direction} onChange={(e) => setForm({ ...form, allowed_direction: e.target.value })} className="w-full px-4 py-2.5 rounded-xl bg-slate-800/50 border border-slate-700/50 text-white text-sm">
                  {directionOptions.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
                </select>
              </label>
              {form.rule_type === 'object_proximity' && (
                <label className="space-y-1 md:col-span-2">
                  <span className="text-xs text-slate-400">敏感点判定半径：{Math.round(sensitiveRadius * 1000) / 10}% 画面宽度</span>
                  <div className="flex items-center gap-3 rounded-xl border border-slate-700/50 bg-slate-800/35 px-4 py-3">
                    <input
                      type="range"
                      min={0.01}
                      max={0.25}
                      step={0.005}
                      value={sensitiveRadius}
                      onChange={(e) => updateSensitiveRadius(Number(e.target.value))}
                      className="h-2 flex-1 accent-cyan-400"
                    />
                    <input
                      type="number"
                      min={0.01}
                      max={0.25}
                      step={0.005}
                      value={sensitiveRadius}
                      onChange={(e) => updateSensitiveRadius(Number(e.target.value))}
                      className="w-24 rounded-lg border border-slate-700/70 bg-slate-950 px-2 py-1.5 text-sm text-white"
                    />
                  </div>
                </label>
              )}
            </div>
            <div className="mt-4 rounded-2xl border border-cyan-500/20 bg-slate-900/60 p-4">
              <div className="flex items-center justify-between mb-3">
                <div>
                  <p className="text-sm font-medium text-white">可视化规则区域</p>
                  <p className="text-xs text-slate-500">在摄像头画面或参考图上标注；点击添加点，拖拽顶点微调位置。</p>
                </div>
                <div className="flex items-center gap-2">
                  <button type="button" onClick={() => fileInputRef.current?.click()} className="p-2 rounded-lg bg-slate-800 text-slate-200 hover:bg-slate-700" title="上传参考图片">
                    <Upload className="w-4 h-4" />
                  </button>
                  <button type="button" onClick={() => form.camera_id && void loadSnapshot(form.camera_id)} disabled={!form.camera_id || backgroundLoading} className="p-2 rounded-lg bg-slate-800 text-slate-200 hover:bg-slate-700 disabled:opacity-40" title="刷新摄像头画面">
                    <RefreshCw className={`w-4 h-4 ${backgroundLoading ? 'animate-spin' : ''}`} />
                  </button>
                  <button type="button" onClick={undoGeometry} disabled={!undoStack.length} className="p-2 rounded-lg bg-slate-800 text-slate-200 hover:bg-slate-700 disabled:opacity-40" title="撤销">
                    <Undo2 className="w-4 h-4" />
                  </button>
                  <button type="button" onClick={clearGeometry} className="px-3 py-2 rounded-lg bg-slate-800 text-slate-200 text-xs hover:bg-slate-700">恢复默认</button>
                </div>
              </div>
              <input ref={fileInputRef} type="file" accept="image/jpeg,image/png" onChange={handleFileInput} className="hidden" />
              <div className="mb-3 flex flex-wrap items-center gap-2 text-xs text-slate-400">
                <button type="button" onClick={() => setFitMode('cover')} className={`px-3 py-1.5 rounded-lg border ${fitMode === 'cover' ? 'border-cyan-400 text-cyan-200 bg-cyan-500/10' : 'border-slate-700 bg-slate-800/60'}`}>裁剪模式</button>
                <button type="button" onClick={() => setFitMode('contain')} className={`px-3 py-1.5 rounded-lg border ${fitMode === 'contain' ? 'border-cyan-400 text-cyan-200 bg-cyan-500/10' : 'border-slate-700 bg-slate-800/60'}`}>适应模式</button>
                <span className="inline-flex items-center gap-1"><Move className="w-3.5 h-3.5" /> Delete 删除顶点，方向键微调，Ctrl+Z 撤销</span>
              </div>
              {(backgroundError || backgroundNotice) && (
                <div className={`mb-3 rounded-xl border px-3 py-2 text-xs ${backgroundError ? 'border-amber-500/30 bg-amber-500/10 text-amber-200' : 'border-cyan-500/30 bg-cyan-500/10 text-cyan-100'}`}>
                  {backgroundError || backgroundNotice}
                </div>
              )}
              <div
                onDragOver={(e) => {
                  e.preventDefault();
                  setIsDragOver(true);
                }}
                onDragLeave={() => setIsDragOver(false)}
                onDrop={handleDrop}
                className={`relative aspect-video w-full overflow-hidden rounded-xl border ${isDragOver ? 'border-cyan-300 border-dashed' : 'border-slate-700/60'} bg-slate-950`}
              >
                {backgroundImage ? (
                  <div
                    className="absolute inset-0 bg-black bg-center bg-no-repeat opacity-75 transition-opacity duration-300"
                    style={{
                      backgroundImage: `url(${backgroundImage})`,
                      backgroundSize: fitMode === 'cover' ? 'cover' : 'contain',
                      filter: 'brightness(0.9) contrast(1.1)',
                    }}
                  />
                ) : (
                  <div className="absolute inset-0 opacity-80" style={{
                    backgroundImage: `linear-gradient(rgba(148,163,184,0.16) 1px, transparent 1px), linear-gradient(90deg, rgba(148,163,184,0.16) 1px, transparent 1px)`,
                    backgroundSize: '40px 40px',
                  }} />
                )}
                <div className="absolute inset-0 bg-gradient-to-b from-black/25 via-transparent to-black/25" />
                {backgroundLoading && (
                  <div className="absolute inset-0 z-20 flex items-center justify-center bg-slate-950/55 text-cyan-100 text-sm">
                    <Loader2 className="mr-2 h-5 w-5 animate-spin" />
                    正在获取画面...
                  </div>
                )}
                {!backgroundImage && !backgroundLoading && (
                  <div className="absolute inset-0 z-10 flex flex-col items-center justify-center text-slate-500 pointer-events-none">
                    <ImageIcon className="mb-2 h-8 w-8" />
                    <span className="text-sm">选择摄像头截图，或拖拽上传参考图片</span>
                  </div>
                )}
                <svg
                  ref={canvasRef}
                  viewBox="0 0 100 56"
                  tabIndex={0}
                  onClick={handleCanvasClick}
                  onPointerMove={handleCanvasPointerMove}
                  onPointerUp={handleCanvasPointerUp}
                  onPointerCancel={handleCanvasPointerUp}
                  onKeyDown={handleCanvasKeyDown}
                  className="absolute inset-0 z-30 h-full w-full cursor-crosshair outline-none"
                >
                  {form.rule_type === 'object_proximity' ? (
                    <>
                      <circle cx={sensitivePoint[0] * 100} cy={sensitivePoint[1] * 56} r={sensitiveRadius * 100} fill="rgba(34,211,238,0.2)" stroke="rgb(34,211,238)" strokeWidth="1.25" vectorEffect="non-scaling-stroke" />
                      <g
                        data-rule-point
                        onPointerDown={(e) => handlePointPointerDown(e, 0)}
                        onMouseEnter={() => setHoverPointIndex(0)}
                        onMouseLeave={() => setHoverPointIndex(null)}
                      >
                        <circle cx={sensitivePoint[0] * 100} cy={sensitivePoint[1] * 56} r={selectedPointIndex === 0 || hoverPointIndex === 0 ? '2.4' : '1.6'} fill={selectedPointIndex === 0 ? 'rgb(251,146,60)' : 'rgb(34,211,238)'} stroke="white" strokeWidth="0.4" vectorEffect="non-scaling-stroke" />
                      </g>
                    </>
                  ) : (
                    <>
                      {geometryPoints.length >= 2 && (
                        <polyline
                          points={geometryPoints.map(([x, y]) => `${x * 100},${y * 56}`).join(' ')}
                          fill={form.rule_type === 'area' || form.rule_type === 'door' ? 'rgba(34,211,238,0.25)' : 'none'}
                          stroke="rgb(34,211,238)"
                          strokeWidth="1.25"
                          vectorEffect="non-scaling-stroke"
                        />
                      )}
                      {geometryPoints.map(([x, y], index) => (
                        <g
                          key={`${x}-${y}-${index}`}
                          data-rule-point
                          onPointerDown={(e) => handlePointPointerDown(e, index)}
                          onDoubleClick={(e) => {
                            e.stopPropagation();
                            deletePoint(index);
                          }}
                          onMouseEnter={() => setHoverPointIndex(index)}
                          onMouseLeave={() => setHoverPointIndex(null)}
                        >
                          <circle cx={x * 100} cy={y * 56} r={selectedPointIndex === index || hoverPointIndex === index ? '2.4' : '1.6'} fill={selectedPointIndex === index ? 'rgb(251,146,60)' : 'rgb(34,211,238)'} stroke="white" strokeWidth="0.4" vectorEffect="non-scaling-stroke" className="drop-shadow-[0_0_6px_rgba(34,211,238,0.8)]" />
                          <text x={x * 100 + 2.2} y={y * 56 - 1.8} fill="white" fontSize="2.8" fontWeight="700" style={{ textShadow: '0 1px 3px rgba(0,0,0,0.9)' }}>{index + 1}</text>
                        </g>
                      ))}
                    </>
                  )}
                </svg>
                {selectedPointIndex !== null && activePoints[selectedPointIndex] && (
                  <div className="absolute right-3 top-3 z-40 rounded-lg bg-slate-950/85 border border-slate-700 px-3 py-2 text-xs text-slate-100">
                    点 {selectedPointIndex + 1}: x {activePoints[selectedPointIndex][0].toFixed(3)}, y {activePoints[selectedPointIndex][1].toFixed(3)}
                    <button type="button" onClick={() => deletePoint(selectedPointIndex)} className="ml-3 text-amber-300 hover:text-amber-200">删除</button>
                  </div>
                )}
              </div>
              <p className="mt-2 text-xs text-slate-500 md:hidden">建议横屏操作以获得更好的顶点编辑体验。</p>
              <details className="mt-3">
                <summary className="text-xs text-slate-400 cursor-pointer">高级：查看/微调坐标数据</summary>
                <textarea value={form.geometry} onChange={(e) => setForm({ ...form, geometry: e.target.value })} className="mt-3 w-full min-h-32 rounded-xl bg-slate-950 border border-slate-700/50 text-slate-200 text-sm p-3 font-mono" />
              </details>
            </div>
            {error && <p className="mt-3 text-sm text-red-400">{error}</p>}
            <div className="flex justify-end gap-3 mt-4">
              <button type="button" onClick={() => { setShowModal(false); resetForm(); }} className="px-5 py-2.5 rounded-xl bg-slate-700 text-white">取消</button>
              <button type="button" onClick={saveRule} disabled={saving || !form.name} className="px-5 py-2.5 rounded-xl bg-cyan-500 text-white disabled:opacity-50 flex items-center gap-2">
                {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : <Check className="w-4 h-4" />}
                保存
              </button>
            </div>
          </div>
        </div>
      )}
    </Sidebar>
  );
}
