'use client';

import { AlertTriangle, Bell, Camera, CheckCircle2, Clock, UserCheck, UserX } from 'lucide-react';
import { Header, Sidebar } from '@/components/Sidebar';

const guardRows = [
  { name: '东门岗', guard: '张值守', status: '在岗', lastSeen: '1 分钟前', response: '已响应 3 条告警', level: 'ok' },
  { name: '监控中心', guard: '李值守', status: '在岗', lastSeen: '刚刚', response: '无超时告警', level: 'ok' },
  { name: '地下车库', guard: '待确认', status: '疑似离岗', lastSeen: '12 分钟前', response: '1 条告警未确认', level: 'warning' },
];

export default function GuardSupervisionPage() {
  const offDutyCount = guardRows.filter((row) => row.level === 'warning').length;

  return (
    <Sidebar currentPath="/guard-supervision">
      <Header
        title="值守监管"
        subtitle="监管监控人员在岗状态、告警响应和离岗提醒"
        statusBadge={
          <div className={`flex items-center gap-2 px-3 py-1.5 rounded-lg border ${offDutyCount ? 'bg-amber-500/10 border-amber-500/30' : 'bg-emerald-500/10 border-emerald-500/30'}`}>
            <UserCheck className={`w-4 h-4 ${offDutyCount ? 'text-amber-400' : 'text-emerald-400'}`} />
            <span className={`text-sm font-medium ${offDutyCount ? 'text-amber-400' : 'text-emerald-400'}`}>
              {offDutyCount ? `${offDutyCount} 个岗位需复核` : '全部在岗'}
            </span>
          </div>
        }
      />

      <div className="flex-1 p-6 overflow-y-auto space-y-6">
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          {[
            { label: '监管岗位', value: '3', icon: Camera, color: 'text-cyan-300' },
            { label: '在岗人员', value: '2', icon: CheckCircle2, color: 'text-emerald-300' },
            { label: '疑似离岗', value: String(offDutyCount), icon: UserX, color: 'text-amber-300' },
            { label: '未响应告警', value: '1', icon: Bell, color: 'text-red-300' },
          ].map((item) => (
            <div key={item.label} className="dashboard-card rounded-2xl p-4">
              <item.icon className={`w-5 h-5 ${item.color} mb-3`} />
              <p className="text-sm text-slate-400">{item.label}</p>
              <p className="text-2xl font-bold text-white">{item.value}</p>
            </div>
          ))}
        </div>

        <div className="dashboard-card rounded-2xl p-5">
          <h3 className="text-lg font-bold text-white mb-4 flex items-center gap-2">
            <UserCheck className="w-5 h-5 text-cyan-400" />
            岗位巡检列表
          </h3>
          <div className="space-y-3">
            {guardRows.map((row) => (
              <div key={row.name} className="rounded-xl bg-slate-800/50 border border-slate-700/50 p-4 flex flex-col md:flex-row md:items-center md:justify-between gap-3">
                <div>
                  <p className="text-white font-medium">{row.name}</p>
                  <p className="text-sm text-slate-500">值守人员：{row.guard}</p>
                </div>
                <div className="flex flex-wrap items-center gap-3 text-sm">
                  <span className={`px-2 py-1 rounded-lg ${row.level === 'warning' ? 'bg-amber-500/10 text-amber-300' : 'bg-emerald-500/10 text-emerald-300'}`}>
                    {row.status}
                  </span>
                  <span className="text-slate-400 flex items-center gap-1">
                    <Clock className="w-4 h-4" />
                    最后出现 {row.lastSeen}
                  </span>
                  <span className="text-slate-400">{row.response}</span>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="dashboard-card rounded-2xl p-5 border border-amber-500/20">
          <h3 className="text-lg font-bold text-white mb-3 flex items-center gap-2">
            <AlertTriangle className="w-5 h-5 text-amber-400" />
            离岗提醒方案
          </h3>
          <p className="text-sm text-slate-300 leading-relaxed">
            通过值班表、监控中心摄像头、人脸识别和告警确认记录联动判断：人员连续未出现、岗位摄像头无人、或高等级告警超过阈值未确认时，系统生成值守提醒并推送给管理员。
          </p>
        </div>
      </div>
    </Sidebar>
  );
}
