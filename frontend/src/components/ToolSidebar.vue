<template>
  <aside class="sidebar">
    <button v-for="item in tools" :key="item.key" class="tool-item"
            :class="{ active: activeTool === item.key }" :title="item.title" @click="$emit('select', item.key)">
      <span class="icon-wrap"><component :is="item.icon" :size="20" :stroke-width="1.8" /></span>
      <span class="label">{{ item.label }}</span>
    </button>
    <div class="sidebar-foot">
      <span class="foot-dot" />
      <span>LOCAL<br>STUDIO</span>
    </div>
  </aside>
</template>

<script setup>
import { Upload, SlidersHorizontal, Crop, Type, Stamp, ScanFace, Sparkles } from '@lucide/vue'
defineProps({ activeTool: String })
defineEmits(['select'])
const tools = [
  { key: 'upload', label: '图片', title: '打开或更换图片', icon: Upload },
  { key: 'adjust', label: '调色', title: '光感、色彩、曲线', icon: SlidersHorizontal },
  { key: 'crop', label: '构图', title: '裁剪与旋转', icon: Crop },
  { key: 'text', label: '文字', title: '添加文字', icon: Type },
  { key: 'watermark', label: '水印', title: '水印', icon: Stamp },
  { key: 'advanced', label: '美颜', title: '人脸检测与局部美颜', icon: ScanFace },
  { key: 'enhance', label: '增强', title: '去雾、锐化、平滑与均衡化', icon: Sparkles },
]
</script>

<style scoped>
.sidebar { width: 82px; flex: 0 0 82px; background: rgba(255,252,243,.92); border-right: 1px solid var(--border-color); padding: 17px 9px 15px; display: flex; flex-direction: column; gap: 5px; }
.tool-item { position: relative; display: flex; flex-direction: column; align-items: center; gap: 3px; padding: 9px 0 7px; font-size: 11px; color: #9a845e; cursor: pointer; border-radius: 11px; transition: background .16s, color .16s; }
.icon-wrap { display: grid; place-items: center; width: 34px; height: 29px; border-radius: 9px; transition: background .16s, color .16s; }
.tool-item:hover { background: #fbf2dc; color: #69502a; }
.tool-item.active { color: #473414; font-weight: 700; background: #fff3d2; }
.tool-item.active .icon-wrap { background: linear-gradient(145deg, #ffe08a, #f6be38); color: #49330b; box-shadow: 0 4px 10px rgba(214,150,16,.20); }
.label { line-height: 1.2; }
.sidebar-foot { margin-top: auto; display: flex; flex-direction: column; align-items: center; gap: 5px; padding-top: 14px; color: #b7a27b; font-size: 7px; line-height: 1.45; letter-spacing: .12em; font-weight: 700; text-align: center; }
.foot-dot { width: 4px; height: 4px; border-radius: 50%; background: #e5b54c; box-shadow: 0 0 0 3px rgba(229,181,76,.15); }
</style>
