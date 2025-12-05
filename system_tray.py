"""
系统托盘模块
使用 pystray 创建系统托盘图标
"""

import threading
from PIL import Image, ImageDraw, ImageFont
import pystray
from pystray import MenuItem as item
from logger import log_info, log_warning


class SystemTray:
    """系统托盘类"""
    
    def __init__(self, on_show_callback=None, on_hide_callback=None, 
                 on_toggle_callback=None, on_exit_callback=None,
                 on_mode_callback=None, get_status_callback=None):
        """
        初始化系统托盘
        
        Args:
            on_show_callback: 显示字幕回调
            on_hide_callback: 隐藏字幕回调
            on_toggle_callback: 切换识别状态回调
            on_exit_callback: 退出程序回调
            on_mode_callback: 切换显示模式回调
            get_status_callback: 获取状态回调
        """
        self.on_show_callback = on_show_callback
        self.on_hide_callback = on_hide_callback
        self.on_toggle_callback = on_toggle_callback
        self.on_exit_callback = on_exit_callback
        self.on_mode_callback = on_mode_callback
        self.get_status_callback = get_status_callback
        
        self.icon = None
        self.running = False
    
    def _create_icon_image(self):
        """
        创建翻译主题的托盘图标
        设计: 两个重叠的语言气泡，代表双语翻译
        """
        size = 64
        image = Image.new('RGBA', (size, size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        
        # 左侧气泡 (英文/源语言) - 蓝色
        # 圆角矩形气泡
        draw.rounded_rectangle([2, 8, 38, 36], radius=6, fill='#2196F3', outline='white', width=1)
        # 气泡尾巴
        draw.polygon([(8, 36), (14, 44), (18, 36)], fill='#2196F3')
        # 英文 "A"
        draw.text((14, 12), "A", fill='white')
        
        # 右侧气泡 (中文/目标语言) - 绿色
        draw.rounded_rectangle([26, 24, 62, 52], radius=6, fill='#4CAF50', outline='white', width=1)
        # 气泡尾巴
        draw.polygon([(46, 52), (52, 60), (56, 52)], fill='#4CAF50')
        # 中文 "中"
        draw.text((38, 28), "中", fill='white')
        
        # 中间的箭头 (表示翻译方向)
        draw.line([36, 30, 28, 30], fill='white', width=2)
        draw.polygon([(28, 27), (22, 30), (28, 33)], fill='white')
        
        return image
    
    def _get_menu(self):
        """获取托盘菜单"""
        # 获取当前状态
        is_running = False
        is_subtitle_visible = True
        display_mode = 'original'
        whisper_loading = True
        whisper_loaded = False
        translator_loading = True
        translator_loaded = False
        
        if self.get_status_callback:
            status = self.get_status_callback()
            is_running = status.get('is_running', False)
            is_subtitle_visible = status.get('is_subtitle_visible', True)
            display_mode = status.get('display_mode', 'original')
            whisper_loading = status.get('whisper_loading', True)
            whisper_loaded = status.get('whisper_loaded', False)
            translator_loading = status.get('translator_loading', True)
            translator_loaded = status.get('translator_loaded', False)
        
        # 根据 Whisper 加载状态设置识别按钮
        if whisper_loading:
            toggle_text = '⏳ 语音识别加载中...'
            toggle_enabled = False
        elif not whisper_loaded:
            toggle_text = '❌ 语音识别加载失败'
            toggle_enabled = False
        elif is_running:
            toggle_text = '⏹ 停止识别'
            toggle_enabled = True
        else:
            toggle_text = '▶ 开始识别'
            toggle_enabled = True
        
        # 显示模式菜单项
        menu_items = [
            item(
                toggle_text,
                self._on_toggle,
                enabled=toggle_enabled
            ),
            pystray.Menu.SEPARATOR,
            item(
                '📺 隐藏字幕' if is_subtitle_visible else '📺 显示字幕',
                self._on_toggle_subtitle
            ),
            pystray.Menu.SEPARATOR,
        ]
        
        # 三个独立的模式按钮，当前模式打勾
        # 仅原文模式 - 只要 Whisper 加载完成就可用
        original_checked = (display_mode == 'original')
        original_enabled = whisper_loaded
        menu_items.append(item(
            '仅原文',
            self._on_mode_original,
            checked=lambda item: original_checked,
            enabled=original_enabled
        ))
        
        # 双语模式 - 需要翻译模型加载完成
        if translator_loading:
            menu_items.append(item(
                '双语 (翻译加载中...)',
                None,
                enabled=False
            ))
        elif not translator_loaded:
            menu_items.append(item(
                '双语 (加载失败)',
                None,
                enabled=False
            ))
        else:
            bilingual_checked = (display_mode == 'bilingual')
            menu_items.append(item(
                '双语',
                self._on_mode_bilingual,
                checked=lambda item: bilingual_checked,
                enabled=True
            ))
        
        # 仅译文模式 - 需要翻译模型加载完成
        if translator_loading:
            menu_items.append(item(
                '仅译文 (翻译加载中...)',
                None,
                enabled=False
            ))
        elif not translator_loaded:
            menu_items.append(item(
                '仅译文 (加载失败)',
                None,
                enabled=False
            ))
        else:
            translated_checked = (display_mode == 'translated')
            menu_items.append(item(
                '仅译文',
                self._on_mode_translated,
                checked=lambda item: translated_checked,
                enabled=True
            ))
        
        menu_items.append(pystray.Menu.SEPARATOR)
        menu_items.append(item('❌ 退出', self._on_exit))
        
        return pystray.Menu(*menu_items)
    
    def _on_toggle_subtitle(self, icon, menu_item):
        """切换字幕显示"""
        # 获取当前状态
        if self.get_status_callback:
            status = self.get_status_callback()
            if status.get('is_subtitle_visible', True):
                if self.on_hide_callback:
                    self.on_hide_callback()
            else:
                if self.on_show_callback:
                    self.on_show_callback()
        # 更新菜单
        self._update_menu()
    
    def _on_toggle(self, icon, menu_item):
        """切换识别状态"""
        if self.on_toggle_callback:
            self.on_toggle_callback()
        # 更新菜单
        self._update_menu()
    
    def _on_mode_original(self, icon, menu_item):
        """切换到仅原文模式"""
        if self.on_mode_callback:
            self.on_mode_callback('original')
        self._update_menu()
    
    def _on_mode_bilingual(self, icon, menu_item):
        """切换到双语模式"""
        if self.on_mode_callback:
            self.on_mode_callback('bilingual')
        self._update_menu()
    
    def _on_mode_translated(self, icon, menu_item):
        """切换到仅译文模式"""
        if self.on_mode_callback:
            self.on_mode_callback('translated')
        self._update_menu()
    
    def _on_mode(self, icon, menu_item):
        """切换显示模式（旧接口，保留兼容）"""
        if self.on_mode_callback:
            self.on_mode_callback()
        # 更新菜单
        self._update_menu()
    
    def _on_exit(self, icon, menu_item):
        """退出程序"""
        self.stop()
        if self.on_exit_callback:
            self.on_exit_callback()
    
    def _update_menu(self):
        """更新托盘菜单"""
        if self.icon:
            self.icon.menu = self._get_menu()
    
    def start(self):
        """启动系统托盘"""
        if not self.running:
            self.running = True
            image = self._create_icon_image()
            menu = self._get_menu()
            
            self.icon = pystray.Icon(
                "RealtimeSubtitle",
                image,
                "实时双语字幕",
                menu
            )
            
            # 在后台线程运行托盘图标
            self.thread = threading.Thread(target=self._run, daemon=True)
            self.thread.start()
            log_info("系统托盘已启动")
    
    def _run(self):
        """运行托盘图标"""
        try:
            self.icon.run()
        except Exception as e:
            log_warning(f"托盘图标错误: {e}")
    
    def stop(self):
        """停止系统托盘"""
        self.running = False
        if self.icon:
            try:
                self.icon.stop()
            except:
                pass
        log_info("系统托盘已停止")
    
    def update_tooltip(self, text):
        """更新托盘图标提示文本"""
        if self.icon:
            self.icon.title = text
