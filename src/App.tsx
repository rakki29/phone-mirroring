import { useMemo, useState } from 'react';
import {
  Check,
  Copy,
  Download,
  FileCode2,
  FolderGit2,
  MonitorSmartphone,
  Play,
  RotateCcw,
  Terminal,
  Wifi,
} from 'lucide-react';

import mainPyRaw from '../main.py?raw';
import requirementsRaw from '../requirements.txt?raw';
import workflowRaw from '../.github/workflows/build.yml?raw';
import readmeRaw from '../README.md?raw';
import { createZipBlob } from './utils/zip';

interface RepoFile {
  id: string;
  path: string;
  name: string;
  language: string;
  summary: string;
  content: string;
}

const REPO_FILES: RepoFile[] = [
  {
    id: 'main',
    path: 'main.py',
    name: 'main.py',
    language: 'Python · CustomTkinter',
    summary: 'Complete Windows GUI application wrapping adb.exe and scrcpy.exe.',
    content: mainPyRaw,
  },
  {
    id: 'requirements',
    path: 'requirements.txt',
    name: 'requirements.txt',
    language: 'Pip Requirements',
    summary: 'Pinned minimum runtime and PyInstaller packaging dependencies.',
    content: requirementsRaw,
  },
  {
    id: 'workflow',
    path: '.github/workflows/build.yml',
    name: 'build.yml',
    language: 'GitHub Actions · YAML',
    summary: 'Compiles 32-bit (x86) ScrcpyController.exe on windows-latest on push to main.',
    content: workflowRaw,
  },
  {
    id: 'readme',
    path: 'README.md',
    name: 'README.md',
    language: 'Markdown',
    summary: 'Setup, local execution, and binary placement guide.',
    content: readmeRaw,
  },
];

type ActiveView = 'files' | 'simulator' | 'workflow';

export default function App() {
  const [activeView, setActiveView] = useState<ActiveView>('files');
  const [selectedFileId, setSelectedFileId] = useState<string>('main');
  const [copiedId, setCopiedId] = useState<string | null>(null);

  // Interactive GUI Command Simulator state mirroring main.py defaults
  const [simSerial, setSimSerial] = useState('R58N123ABCD');
  const [simIp, setSimIp] = useState('192.168.1.42');
  const [simPort, setSimPort] = useState('5555');
  const [simDpi, setSimDpi] = useState('280');
  const [simResolution, setSimResolution] = useState('');
  const [simBitrate, setSimBitrate] = useState('8M');
  const [simFps, setSimFps] = useState('60');
  const [simMaxSize, setSimMaxSize] = useState('Native');
  const [simStreamProfile, setSimStreamProfile] = useState<'auto' | 'wifi-balanced' | 'wifi-low' | 'usb-high' | 'custom'>('auto');
  const [simScreenOff, setSimScreenOff] = useState(true);
  const [simStayAwake, setSimStayAwake] = useState(true);
  const [simNoAudio, setSimNoAudio] = useState(false);
  const [simTransport, setSimTransport] = useState<'usb' | 'wifi'>('usb');
  const [simTabletActive, setSimTabletActive] = useState(false);
  const [simLogs, setSimLogs] = useState<string[]>([
    '[19:58:12] Using adb: C:\\ScrcpyController\\adb.exe',
    '[19:58:12] Using scrcpy: C:\\ScrcpyController\\scrcpy.exe',
    '[19:58:13] Detected device R58N123ABCD (USB) · Local IP 192.168.1.42',
  ]);

  const activeFile = useMemo(
    () => REPO_FILES.find((f) => f.id === selectedFileId) ?? REPO_FILES[0],
    [selectedFileId]
  );

  const lineCount = useMemo(
    () => activeFile.content.split('\n').length,
    [activeFile.content]
  );

  const activeTarget = simTransport === 'wifi' ? `${simIp || '192.168.1.42'}:${simPort || '5555'}` : simSerial;

  const scrcpyCommand = useMemo(() => {
    let bitrate = simBitrate;
    let fps = simFps;
    let maxSize = simMaxSize;
    let useH264 = false;

    if (simStreamProfile === 'auto') {
      useH264 = true;
      if (simTransport === 'wifi') {
        bitrate = '4M';
        fps = '60';
        maxSize = '1600';
      } else {
        bitrate = '16M';
        fps = '60';
        maxSize = 'Native';
      }
    } else if (simStreamProfile === 'wifi-balanced') {
      bitrate = '4M';
      fps = '60';
      maxSize = '1600';
      useH264 = true;
    } else if (simStreamProfile === 'wifi-low') {
      bitrate = '2M';
      fps = '60';
      maxSize = '1280';
      useH264 = true;
    } else if (simStreamProfile === 'usb-high') {
      bitrate = '16M';
      fps = '60';
      maxSize = 'Native';
      useH264 = true;
    }

    const parts = [
      'scrcpy.exe',
      '--serial',
      activeTarget,
      '--video-bit-rate',
      bitrate,
    ];
    if (fps !== 'Unlimited') {
      parts.push('--max-fps', fps);
    }
    if (maxSize !== 'Native') {
      parts.push('--max-size', maxSize);
    }
    if (useH264) {
      parts.push('--video-codec=h264');
    }
    if (simScreenOff) parts.push('--turn-screen-off');
    if (simStayAwake) parts.push('--stay-awake');
    if (simNoAudio) parts.push('--no-audio');
    return parts.join(' ');
  }, [activeTarget, simBitrate, simFps, simMaxSize, simStreamProfile, simTransport, simScreenOff, simStayAwake, simNoAudio]);

  const handleCopy = async (id: string, text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedId(id);
      setTimeout(() => setCopiedId((prev) => (prev === id ? null : prev)), 1800);
    } catch {
      // Clipboard blocked in restricted frames
    }
  };

  const handleDownloadSingle = (file: RepoFile) => {
    const blob = new Blob([file.content], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = file.name;
    anchor.click();
    URL.revokeObjectURL(url);
  };

  const handleDownloadZip = () => {
    const blob = createZipBlob(
      REPO_FILES.map((file) => ({
        path: file.path,
        content: file.content,
      }))
    );
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = 'scrcpy-controller-repo.zip';
    anchor.click();
    URL.revokeObjectURL(url);
  };

  const appendSimLog = (entry: string) => {
    const now = new Date();
    const hh = String(now.getHours()).padStart(2, '0');
    const mm = String(now.getMinutes()).padStart(2, '0');
    const ss = String(now.getSeconds()).padStart(2, '0');
    setSimLogs((prev) => [...prev.slice(-14), `[${hh}:${mm}:${ss}] ${entry}`]);
  };

  return (
    <div className="min-h-screen bg-[#0B0F17] text-slate-200 flex flex-col">
      {/* Three-Zone Top Bar */}
      <header className="border-b border-slate-800/90 bg-[#0E131F] px-6 py-3.5">
        <div className="max-w-[1360px] mx-auto flex items-center justify-between gap-8">
          <a
            href="#top"
            onClick={(e) => {
              e.preventDefault();
              setActiveView('files');
            }}
            className="text-base font-semibold tracking-tight text-slate-100 whitespace-nowrap shrink-0"
          >
            Scrcpy Controller
          </a>

          <nav className="flex items-center gap-6 text-sm font-medium">
            <button
              type="button"
              onClick={() => setActiveView('files')}
              className={`whitespace-nowrap shrink-0 transition-colors py-1 border-b-2 ${
                activeView === 'files'
                  ? 'text-slate-100 border-sky-500'
                  : 'text-slate-400 border-transparent hover:text-slate-200'
              }`}
            >
              Source Files
            </button>
            <button
              type="button"
              onClick={() => setActiveView('simulator')}
              className={`whitespace-nowrap shrink-0 transition-colors py-1 border-b-2 ${
                activeView === 'simulator'
                  ? 'text-slate-100 border-sky-500'
                  : 'text-slate-400 border-transparent hover:text-slate-200'
              }`}
            >
              Command Preview
            </button>
            <button
              type="button"
              onClick={() => setActiveView('workflow')}
              className={`whitespace-nowrap shrink-0 transition-colors py-1 border-b-2 ${
                activeView === 'workflow'
                  ? 'text-slate-100 border-sky-500'
                  : 'text-slate-400 border-transparent hover:text-slate-200'
              }`}
            >
              Build Pipeline
            </button>
          </nav>

          <div className="shrink-0">
            <button
              type="button"
              onClick={handleDownloadZip}
              className="inline-flex items-center gap-2 px-4 py-2 text-xs font-semibold text-slate-950 bg-sky-400 hover:bg-sky-300 rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer"
            >
              <Download className="w-3.5 h-3.5" />
              Download Repo ZIP
            </button>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="flex-1 max-w-[1360px] w-full mx-auto px-6 py-6">
        {activeView === 'files' && (
          <div className="grid grid-cols-1 lg:grid-cols-[270px_1fr] gap-6 items-start">
            {/* Repository Tree Sidebar */}
            <aside className="border border-slate-800 rounded-lg bg-[#111726] overflow-hidden">
              <div className="px-4 py-3 border-b border-slate-800 flex items-center justify-between">
                <span className="text-xs font-semibold text-slate-300 flex items-center gap-2">
                  <FolderGit2 className="w-4 h-4 text-sky-400" />
                  Repository Files
                </span>
                <span className="text-xs font-mono tabular-nums text-slate-500">
                  {REPO_FILES.length} files
                </span>
              </div>

              <div className="divide-y divide-slate-800/70">
                {REPO_FILES.map((file) => {
                  const isSelected = file.id === activeFile.id;
                  return (
                    <button
                      key={file.id}
                      type="button"
                      onClick={() => setSelectedFileId(file.id)}
                      className={`w-full text-left px-4 py-3 transition-colors cursor-pointer ${
                        isSelected
                          ? 'bg-sky-500/10 text-slate-100'
                          : 'text-slate-400 hover:bg-slate-800/40 hover:text-slate-200'
                      }`}
                    >
                      <div className="flex items-center gap-2 font-mono text-xs font-medium truncate">
                        <FileCode2
                          className={`w-3.5 h-3.5 shrink-0 ${
                            isSelected ? 'text-sky-400' : 'text-slate-500'
                          }`}
                        />
                        <span className="truncate">{file.path}</span>
                      </div>
                      <p className="mt-1 text-xs text-slate-500 line-clamp-2">
                        {file.summary}
                      </p>
                    </button>
                  );
                })}
              </div>
            </aside>

            {/* File Viewer */}
            <section className="border border-slate-800 rounded-lg bg-[#111726] overflow-hidden min-w-0">
              <div className="px-5 py-3.5 border-b border-slate-800 flex flex-wrap items-center justify-between gap-4">
                <div className="min-w-0">
                  <h1 className="font-mono text-sm font-semibold text-slate-100 truncate">
                    {activeFile.path}
                  </h1>
                  <div className="mt-0.5 flex items-center gap-2 text-xs text-slate-400">
                    <span>{activeFile.language}</span>
                    <span aria-hidden="true">·</span>
                    <span className="font-mono tabular-nums">{lineCount} lines</span>
                  </div>
                </div>

                <div className="flex items-center gap-2 shrink-0">
                  <button
                    type="button"
                    onClick={() => handleCopy(activeFile.id, activeFile.content)}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-slate-200 bg-slate-800 hover:bg-slate-700 rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer"
                  >
                    {copiedId === activeFile.id ? (
                      <>
                        <Check className="w-3.5 h-3.5 text-emerald-400" />
                        Copied
                      </>
                    ) : (
                      <>
                        <Copy className="w-3.5 h-3.5" />
                        Copy File
                      </>
                    )}
                  </button>

                  <button
                    type="button"
                    onClick={() => handleDownloadSingle(activeFile)}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-slate-200 border border-slate-700 hover:bg-slate-800 rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer"
                  >
                    <Download className="w-3.5 h-3.5" />
                    Download
                  </button>
                </div>
              </div>

              <div className="overflow-x-auto max-h-[680px] bg-[#0B0F17]">
                <pre className="p-5 text-xs leading-6 font-mono text-slate-300 tabular-nums">
                  <code>{activeFile.content}</code>
                </pre>
              </div>
            </section>
          </div>
        )}

        {activeView === 'simulator' && (
          <div className="space-y-6">
            <div className="flex flex-wrap items-baseline justify-between gap-4 border-b border-slate-800 pb-4">
              <div>
                <h1 className="text-xl font-semibold text-slate-100">
                  Desktop Control Panel & Command Preview
                </h1>
                <p className="mt-1 text-sm text-slate-400">
                  Interactive preview of the exact ADB and Scrcpy CLI arguments constructed by{' '}
                  <span className="font-mono text-slate-300">main.py</span>.
                </p>
              </div>
              <div className="text-xs font-mono text-slate-400">
                Target: <span className="text-sky-400">{activeTarget}</span>
              </div>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              {/* Wireless ADB Controls */}
              <div className="border border-slate-800 rounded-lg bg-[#111726] p-5 space-y-4">
                <div className="flex items-center justify-between">
                  <h2 className="text-sm font-semibold text-slate-100 flex items-center gap-2">
                    <Wifi className="w-4 h-4 text-sky-400" />
                    1. Device & Wireless ADB
                  </h2>
                  <span className="text-xs text-slate-400">
                    Mode: {simTransport === 'usb' ? 'USB' : 'TCP/IP'}
                  </span>
                </div>

                <div className="grid grid-cols-2 gap-3 text-xs">
                  <label className="space-y-1.5">
                    <span className="block text-slate-400">USB Serial</span>
                    <input
                      type="text"
                      value={simSerial}
                      onChange={(e) => setSimSerial(e.target.value)}
                      className="w-full px-3 py-2 rounded-md bg-[#0B0F17] border border-slate-800 font-mono text-slate-200 focus:outline-none focus:border-sky-500"
                    />
                  </label>
                  <label className="space-y-1.5">
                    <span className="block text-slate-400">Detected Wi-Fi IP</span>
                    <input
                      type="text"
                      value={simIp}
                      onChange={(e) => setSimIp(e.target.value)}
                      className="w-full px-3 py-2 rounded-md bg-[#0B0F17] border border-slate-800 font-mono text-slate-200 focus:outline-none focus:border-sky-500"
                    />
                  </label>
                </div>

                <div className="flex items-end gap-3 text-xs">
                  <label className="w-28 space-y-1.5">
                    <span className="block text-slate-400">TCP Port</span>
                    <input
                      type="text"
                      value={simPort}
                      onChange={(e) => setSimPort(e.target.value)}
                      className="w-full px-3 py-2 rounded-md bg-[#0B0F17] border border-slate-800 font-mono tabular-nums text-slate-200 focus:outline-none focus:border-sky-500"
                    />
                  </label>
                  <button
                    type="button"
                    onClick={() => {
                      setSimTransport('wifi');
                      appendSimLog(`adb -s ${simSerial} tcpip ${simPort}`);
                      appendSimLog(`adb connect ${simIp}:${simPort} -> connected`);
                    }}
                    className="px-4 py-2 rounded-md bg-sky-500 hover:bg-sky-400 text-slate-950 font-semibold transition-colors whitespace-nowrap shrink-0 cursor-pointer"
                  >
                    Enable & Connect Wi-Fi
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setSimTransport('usb');
                      appendSimLog(`adb disconnect ${simIp}:${simPort}`);
                    }}
                    className="px-4 py-2 rounded-md bg-slate-800 hover:bg-slate-700 text-slate-200 font-medium transition-colors whitespace-nowrap shrink-0 cursor-pointer"
                  >
                    Disconnect
                  </button>
                </div>
              </div>

              {/* Instant Tablet Mode */}
              <div className="border border-slate-800 rounded-lg bg-[#111726] p-5 space-y-4">
                <div className="flex items-center justify-between">
                  <h2 className="text-sm font-semibold text-slate-100 flex items-center gap-2">
                    <MonitorSmartphone className="w-4 h-4 text-teal-400" />
                    2. Instant Tablet Mode
                  </h2>
                  <span className="text-xs font-mono tabular-nums text-slate-400">
                    Active DPI: {simTabletActive ? `${simDpi} dpi` : '420 dpi (Default)'}
                  </span>
                </div>

                <div className="grid grid-cols-2 gap-3 text-xs">
                  <label className="space-y-1.5">
                    <span className="block text-slate-400">Target DPI</span>
                    <input
                      type="text"
                      value={simDpi}
                      onChange={(e) => setSimDpi(e.target.value)}
                      className="w-full px-3 py-2 rounded-md bg-[#0B0F17] border border-slate-800 font-mono tabular-nums text-slate-200 focus:outline-none focus:border-teal-500"
                    />
                  </label>
                  <label className="space-y-1.5">
                    <span className="block text-slate-400">Resolution Override (Optional)</span>
                    <input
                      type="text"
                      placeholder="1920x1200"
                      value={simResolution}
                      onChange={(e) => setSimResolution(e.target.value)}
                      className="w-full px-3 py-2 rounded-md bg-[#0B0F17] border border-slate-800 font-mono tabular-nums text-slate-200 focus:outline-none focus:border-teal-500"
                    />
                  </label>
                </div>

                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <span className="text-slate-400 mr-1">Favorites:</span>
                  <button
                    type="button"
                    onClick={() => {
                      setSimDpi('280');
                      setSimResolution('');
                      setSimTabletActive(true);
                      appendSimLog(`adb -s ${activeTarget} shell wm density 280`);
                    }}
                    className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-200 transition-colors cursor-pointer"
                  >
                    Tablet 280
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setSimDpi('320');
                      setSimResolution('');
                      setSimTabletActive(true);
                      appendSimLog(`adb -s ${activeTarget} shell wm density 320`);
                    }}
                    className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-200 transition-colors cursor-pointer"
                  >
                    Compact 320
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setSimDpi('280');
                      setSimResolution('1920x1200');
                      setSimTabletActive(true);
                      appendSimLog(`adb -s ${activeTarget} shell wm density 280`);
                      appendSimLog(`adb -s ${activeTarget} shell wm size 1920x1200`);
                    }}
                    className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-200 transition-colors cursor-pointer"
                  >
                    Wide 1920x1200
                  </button>
                </div>

                <div className="flex items-center gap-3 text-xs">
                  <button
                    type="button"
                    onClick={() => {
                      setSimTabletActive(true);
                      appendSimLog(`adb -s ${activeTarget} shell wm density ${simDpi}`);
                      if (simResolution.trim()) {
                        appendSimLog(`adb -s ${activeTarget} shell wm size ${simResolution.trim()}`);
                      }
                    }}
                    className="px-4 py-2 rounded-md bg-teal-600 hover:bg-teal-500 text-white font-semibold transition-colors whitespace-nowrap shrink-0 cursor-pointer"
                  >
                    Apply Tablet Mode
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setSimTabletActive(false);
                      appendSimLog(`adb -s ${activeTarget} shell wm density reset`);
                      appendSimLog(`adb -s ${activeTarget} shell wm size reset`);
                    }}
                    className="inline-flex items-center gap-1.5 px-4 py-2 rounded-md bg-slate-800 hover:bg-slate-700 text-slate-200 font-medium transition-colors whitespace-nowrap shrink-0 cursor-pointer"
                  >
                    <RotateCcw className="w-3.5 h-3.5" />
                    Reset Display
                  </button>
                </div>
              </div>
            </div>

            {/* Scrcpy Launcher Config + Generated Command */}
            <div className="border border-slate-800 rounded-lg bg-[#111726] p-5 space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-4">
                <h2 className="text-sm font-semibold text-slate-100">
                  3. Scrcpy Launcher Configuration
                </h2>
                <button
                  type="button"
                  onClick={() => appendSimLog(`LAUNCH: ${scrcpyCommand}`)}
                  className="inline-flex items-center gap-2 px-4 py-2 rounded-md bg-sky-400 hover:bg-sky-300 text-slate-950 text-xs font-semibold transition-colors whitespace-nowrap shrink-0 cursor-pointer"
                >
                  <Play className="w-3.5 h-3.5" />
                  Simulate Launch
                </button>
              </div>

              <div className="flex flex-wrap items-center gap-6 text-xs">
                <label className="flex items-center gap-2">
                  <span className="text-slate-400">Profile</span>
                  <select
                    value={simStreamProfile}
                    onChange={(e) => {
                      const val = e.target.value as typeof simStreamProfile;
                      setSimStreamProfile(val);
                      if (val === 'wifi-balanced') {
                        setSimBitrate('4M');
                        setSimFps('60');
                        setSimMaxSize('1600');
                      } else if (val === 'wifi-low') {
                        setSimBitrate('2M');
                        setSimFps('60');
                        setSimMaxSize('1280');
                      } else if (val === 'usb-high') {
                        setSimBitrate('16M');
                        setSimFps('60');
                        setSimMaxSize('Native');
                      }
                    }}
                    className="px-2.5 py-1.5 rounded-md bg-[#0B0F17] border border-slate-800 text-slate-200"
                  >
                    <option value="auto">Auto (Dynamic USB / Wi-Fi)</option>
                    <option value="wifi-balanced">Wi-Fi Balanced</option>
                    <option value="wifi-low">Wi-Fi Low-Lag</option>
                    <option value="usb-high">USB High Quality</option>
                    <option value="custom">Custom</option>
                  </select>
                </label>

                <label className="flex items-center gap-2">
                  <span className="text-slate-400">Bitrate</span>
                  <select
                    value={simBitrate}
                    onChange={(e) => {
                      setSimBitrate(e.target.value);
                      setSimStreamProfile('custom');
                    }}
                    className="px-2.5 py-1.5 rounded-md bg-[#0B0F17] border border-slate-800 font-mono text-slate-200"
                  >
                    {['2M', '4M', '8M', '12M', '16M', '24M'].map((rate) => (
                      <option key={rate} value={rate}>
                        {rate}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="flex items-center gap-2">
                  <span className="text-slate-400">Max FPS</span>
                  <select
                    value={simFps}
                    onChange={(e) => {
                      setSimFps(e.target.value);
                      setSimStreamProfile('custom');
                    }}
                    className="px-2.5 py-1.5 rounded-md bg-[#0B0F17] border border-slate-800 font-mono text-slate-200"
                  >
                    {['30', '60', '90', '120', 'Unlimited'].map((fps) => (
                      <option key={fps} value={fps}>
                        {fps}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="flex items-center gap-2">
                  <span className="text-slate-400">Max Size</span>
                  <select
                    value={simMaxSize}
                    onChange={(e) => {
                      setSimMaxSize(e.target.value);
                      setSimStreamProfile('custom');
                    }}
                    className="px-2.5 py-1.5 rounded-md bg-[#0B0F17] border border-slate-800 font-mono text-slate-200"
                  >
                    {['Native', '1920', '1600', '1280', '1024'].map((sz) => (
                      <option key={sz} value={sz}>
                        {sz}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="inline-flex items-center gap-2 cursor-pointer text-slate-300">
                  <input
                    type="checkbox"
                    checked={simScreenOff}
                    onChange={(e) => setSimScreenOff(e.target.checked)}
                    className="accent-sky-400"
                  />
                  <span className="font-mono">--turn-screen-off</span>
                </label>

                <label className="inline-flex items-center gap-2 cursor-pointer text-slate-300">
                  <input
                    type="checkbox"
                    checked={simStayAwake}
                    onChange={(e) => setSimStayAwake(e.target.checked)}
                    className="accent-sky-400"
                  />
                  <span className="font-mono">--stay-awake</span>
                </label>

                <label className="inline-flex items-center gap-2 cursor-pointer text-slate-300">
                  <input
                    type="checkbox"
                    checked={simNoAudio}
                    onChange={(e) => setSimNoAudio(e.target.checked)}
                    className="accent-sky-400"
                  />
                  <span className="font-mono">--no-audio</span>
                </label>
              </div>

              <div className="rounded-md bg-[#0B0F17] border border-slate-800 px-4 py-3 flex items-center justify-between gap-4">
                <code className="text-xs font-mono text-sky-300 break-all">
                  {scrcpyCommand}
                </code>
                <button
                  type="button"
                  onClick={() => handleCopy('scrcpy-cmd', scrcpyCommand)}
                  className="inline-flex items-center gap-1.5 px-2.5 py-1 text-xs font-medium text-slate-300 bg-slate-800 hover:bg-slate-700 rounded transition-colors whitespace-nowrap shrink-0 cursor-pointer"
                >
                  {copiedId === 'scrcpy-cmd' ? (
                    <>
                      <Check className="w-3.5 h-3.5 text-emerald-400" />
                      Copied
                    </>
                  ) : (
                    <>
                      <Copy className="w-3.5 h-3.5" />
                      Copy
                    </>
                  )}
                </button>
              </div>

              <div className="rounded-md bg-[#0B0F17] border border-slate-800 p-4">
                <div className="flex items-center justify-between mb-2">
                  <span className="text-xs font-semibold text-slate-400 flex items-center gap-1.5">
                    <Terminal className="w-3.5 h-3.5" />
                    Simulated Activity Log
                  </span>
                  <button
                    type="button"
                    onClick={() => setSimLogs([])}
                    className="text-xs text-slate-500 hover:text-slate-300 cursor-pointer"
                  >
                    Clear
                  </button>
                </div>
                <div className="font-mono text-xs text-slate-300 space-y-1 max-h-40 overflow-y-auto tabular-nums">
                  {simLogs.length === 0 ? (
                    <p className="text-slate-600">No log entries yet.</p>
                  ) : (
                    simLogs.map((line, i) => <div key={i}>{line}</div>)
                  )}
                </div>
              </div>
            </div>
          </div>
        )}

        {activeView === 'workflow' && (
          <div className="space-y-6">
            <div className="border-b border-slate-800 pb-4">
              <h1 className="text-xl font-semibold text-slate-100">
                GitHub Actions & Windows Distribution Checklist
              </h1>
              <p className="mt-1 text-sm text-slate-400">
                Automated single-file Windows compilation configured in{' '}
                <span className="font-mono text-slate-300">.github/workflows/build.yml</span>.
              </p>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
              <div className="border border-slate-800 rounded-lg bg-[#111726] p-5 space-y-2">
                <div className="text-xs font-mono text-sky-400">01. Repository Push</div>
                <h2 className="text-sm font-semibold text-slate-100">
                  Push files to main branch
                </h2>
                <p className="text-xs leading-relaxed text-slate-400">
                  Upload <span className="font-mono text-slate-300">main.py</span>,{' '}
                  <span className="font-mono text-slate-300">requirements.txt</span>, and{' '}
                  <span className="font-mono text-slate-300">.github/workflows/build.yml</span> to
                  GitHub. Every push to <span className="font-mono text-slate-300">main</span>{' '}
                  triggers the <span className="font-mono text-slate-300">windows-latest</span>{' '}
                  runner.
                </p>
              </div>

              <div className="border border-slate-800 rounded-lg bg-[#111726] p-5 space-y-2">
                <div className="text-xs font-mono text-sky-400">02. PyInstaller Compile</div>
                <h2 className="text-sm font-semibold text-slate-100">
                  Collect CustomTkinter assets
                </h2>
                <p className="text-xs leading-relaxed text-slate-400">
                  Runs{' '}
                  <span className="font-mono text-slate-300">
                    pyinstaller --onefile --windowed --name ScrcpyController --collect-all customtkinter main.py
                  </span>{' '}
                  under 32-bit Python 3.11 (<span className="font-mono text-slate-300">x86</span>) so theme JSONs and assets bundle cleanly inside{' '}
                  <span className="font-mono text-slate-300">dist/ScrcpyController.exe</span>.
                </p>
              </div>

              <div className="border border-slate-800 rounded-lg bg-[#111726] p-5 space-y-2">
                <div className="text-xs font-mono text-sky-400">03. Windows Execution</div>
                <h2 className="text-sm font-semibold text-slate-100">
                  Pair with Scrcpy binaries
                </h2>
                <p className="text-xs leading-relaxed text-slate-400">
                  Download the <span className="font-mono text-slate-300">ScrcpyController-Windows-x86</span>{' '}
                  artifact from the GitHub Actions run and place{' '}
                  <span className="font-mono text-slate-300">ScrcpyController.exe</span> directly
                  inside your extracted 32-bit or 64-bit Scrcpy folder beside{' '}
                  <span className="font-mono text-slate-300">adb.exe</span> and{' '}
                  <span className="font-mono text-slate-300">scrcpy.exe</span>.
                </p>
              </div>
            </div>

            <div className="border border-slate-800 rounded-lg bg-[#111726] overflow-hidden">
              <div className="px-5 py-3 border-b border-slate-800 flex items-center justify-between">
                <span className="font-mono text-xs font-semibold text-slate-200">
                  .github/workflows/build.yml
                </span>
                <button
                  type="button"
                  onClick={() => handleCopy('workflow-tab', workflowRaw)}
                  className="inline-flex items-center gap-1.5 px-3 py-1 text-xs font-medium text-slate-200 bg-slate-800 hover:bg-slate-700 rounded transition-colors cursor-pointer"
                >
                  {copiedId === 'workflow-tab' ? (
                    <>
                      <Check className="w-3.5 h-3.5 text-emerald-400" />
                      Copied
                    </>
                  ) : (
                    <>
                      <Copy className="w-3.5 h-3.5" />
                      Copy Workflow
                    </>
                  )}
                </button>
              </div>
              <pre className="p-5 text-xs leading-6 font-mono text-slate-300 overflow-x-auto bg-[#0B0F17]">
                <code>{workflowRaw}</code>
              </pre>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
