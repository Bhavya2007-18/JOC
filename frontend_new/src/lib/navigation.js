import { Gauge, HardDrive, History, Lightbulb, ListTree, ShieldCheck, SlidersHorizontal, Activity } from 'lucide-react';

export const PAGES = [
  { name: 'Overview', path: '/', icon: Gauge },
  { name: 'Processes', path: '/processes', icon: ListTree },
  { name: 'Tweaks', path: '/tweaks', icon: SlidersHorizontal },
  { name: 'Storage', path: '/storage', icon: HardDrive },
  { name: 'Security', path: '/security', icon: ShieldCheck },
  { name: 'Insights', path: '/insights', icon: Lightbulb },
  { name: 'Stress test', path: '/stress-test', icon: Activity },
  { name: 'History', path: '/history', icon: History },
];
