"""
字幕窗口模块
使用 Tkinter 创建透明悬浮字幕窗口
"""

import threading
from tkinter import Tk, Toplevel, Label, Canvas, Menu
from settings import settings


class SubtitleWindow:
    """字幕窗口类，显示双语字幕"""
    
    def __init__(self, root: Tk, on_close_callback=None):
        """
        初始化字幕窗口
        
        Args:
            root: 主窗口 Tk 实例
            on_close_callback: 关闭回调函数
        """
        self.root = root
        self.window = None
        self.label = None
        self.clear_timer = None
        self.visible = False
        self.on_close_callback = on_close_callback
        
        self._create_window()
    
    def _create_window(self):
        """创建字幕窗口"""
        # 使用 Toplevel 而不是 Tk，避免多个主循环冲突
        self.window = Toplevel(self.root)
        self.window.title("字幕")
        
        # 从 settings 加载配置
        self.font = settings.subtitle_font
        self.font_size = settings.subtitle_font_size
        self.fg_color = settings.subtitle_fg_color
        self.bg_color = settings.subtitle_bg_color
        self.opacity = settings.subtitle_opacity
        self.min_width = settings.subtitle_min_width
        self.min_height = settings.subtitle_min_height
        self.clear_delay = settings.subtitle_clear_delay
        
        # 无边框窗口
        self.window.overrideredirect(True)
        
        # 置顶显示
        self.window.attributes("-topmost", True)
        
        # 设置透明度
        self.window.attributes("-alpha", self.opacity)
        
        # 设置背景色
        self.window.configure(bg=self.bg_color)
        
        # 设置最小尺寸
        self.window.minsize(self.min_width, self.min_height)
        
        # 设置初始位置（屏幕底部中央）
        screen_width = self.window.winfo_screenwidth()
        screen_height = self.window.winfo_screenheight()
        x = (screen_width - self.min_width) // 2
        y = screen_height - self.min_height - 100
        self.window.geometry(f"{self.min_width}x{self.min_height}+{x}+{y}")
        
        # 创建字幕标签
        self.label = Label(
            self.window,
            text="",
            font=(self.font, self.font_size),
            fg=self.fg_color,
            bg=self.bg_color,
            wraplength=self.min_width - 20,
            justify="center"
        )
        self.label.pack(expand=True, fill='both', padx=10, pady=10)
        
        # 绑定拖动事件
        self._setup_drag()
        
        # 创建调整大小的控件
        self._setup_resize()
        
        # 创建右键菜单
        self._setup_context_menu()
        
        # 初始隐藏
        self.window.withdraw()
    
    def _setup_drag(self):
        """设置窗口拖动功能"""
        def start_move(event):
            self.window.x = event.x
            self.window.y = event.y
        
        def do_move(event):
            x = self.window.winfo_pointerx() - self.window.x
            y = self.window.winfo_pointery() - self.window.y
            self.window.geometry(f"+{x}+{y}")
        
        self.label.bind("<Button-1>", start_move)
        self.label.bind("<B1-Motion>", do_move)
    
    def _setup_resize(self):
        """设置窗口大小调整功能"""
        # 创建调整大小的角落控件
        resize_canvas = Canvas(
            self.window,
            width=15, height=15,
            bg=self.bg_color,
            highlightthickness=0,
            cursor='size_nw_se'
        )
        resize_canvas.place(relx=1.0, rely=1.0, anchor='se')
        resize_canvas.create_polygon(0, 15, 15, 0, 15, 15, fill='grey')
        
        def start_resize(event):
            self.window.resize_x = event.x_root
            self.window.resize_y = event.y_root
        
        def do_resize(event):
            new_width = max(self.min_width, 
                          self.window.winfo_width() + (event.x_root - self.window.resize_x))
            new_height = max(self.min_height,
                           self.window.winfo_height() + (event.y_root - self.window.resize_y))
            self.window.geometry(f"{new_width}x{new_height}")
            self.window.resize_x = event.x_root
            self.window.resize_y = event.y_root
            # 更新标签的换行宽度
            self.label.config(wraplength=new_width - 20)
        
        resize_canvas.bind("<Button-1>", start_resize)
        resize_canvas.bind("<B1-Motion>", do_resize)
    
    def _setup_context_menu(self):
        """设置右键菜单"""
        self.context_menu = Menu(self.window, tearoff=0)
        self.context_menu.add_command(label="隐藏字幕", command=self.hide)
        self.context_menu.add_separator()
        self.context_menu.add_command(label="退出程序", command=self._on_exit)
        
        def show_context_menu(event):
            try:
                self.context_menu.tk_popup(event.x_root, event.y_root)
            finally:
                self.context_menu.grab_release()
        
        self.label.bind("<Button-3>", show_context_menu)
        self.window.bind("<Button-3>", show_context_menu)
    
    def _on_exit(self):
        """退出程序"""
        if self.on_close_callback:
            self.on_close_callback()
    
    def update_subtitle(self, original: str, translated: str, show_both: bool = True, auto_clear: bool = True):
        """
        更新字幕内容
        
        Args:
            original: 原文
            translated: 翻译
            show_both: 是否显示双语
            auto_clear: 是否自动清除（状态信息设为 False）
        """
        if show_both and original != translated:
            text = f"{original}\n{translated}"
        else:
            text = translated
        
        # 在主线程中更新
        def update():
            self.label.config(text=text)
            self.label.update_idletasks()
            
            # 取消之前的清除计时器
            if self.clear_timer:
                self.clear_timer.cancel()
                self.clear_timer = None
            
            # 只有 auto_clear=True 时才启动清除计时器
            if auto_clear:
                self.clear_timer = threading.Timer(
                    self.clear_delay,
                    self._clear_subtitle
                )
                self.clear_timer.start()
        
        self.window.after(0, update)
    
    def _clear_subtitle(self):
        """清除字幕"""
        def clear():
            self.label.config(text="")
            self.label.update_idletasks()
        self.window.after(0, clear)
    
    def show(self):
        """显示字幕窗口"""
        self.visible = True
        self.window.deiconify()
    
    def hide(self):
        """隐藏字幕窗口"""
        self.visible = False
        self.window.withdraw()
    
    def toggle(self):
        """切换显示/隐藏"""
        if self.visible:
            self.hide()
        else:
            self.show()
        return self.visible
    
    def is_visible(self):
        """检查是否可见"""
        return self.visible
    
    def update(self):
        """更新窗口"""
        try:
            self.window.update()
        except:
            pass
    
    def destroy(self):
        """销毁窗口"""
        if self.clear_timer:
            self.clear_timer.cancel()
        try:
            self.window.destroy()
        except:
            pass
