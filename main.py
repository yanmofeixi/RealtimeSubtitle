"""
RealtimeSubtitle - 实时双语字幕系统
主程序入口（无GUI版本，仅托盘控制）
"""

import queue
import threading
import ctypes
import tkinter as tk

from audio_capture import AudioCapture
from speech_recognizer import SpeechRecognizer
from translator import Translator
from subtitle_window import SubtitleWindow
from system_tray import SystemTray
from logger import log_info, log_warning, log_error


# 设置应用程序 ID（Windows 任务栏图标）
myappid = 'realtime.subtitle.app.1.0'
ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(myappid)


class RealtimeSubtitleApp:
    """实时字幕应用主类（无GUI版本）"""
    
    def __init__(self):
        """初始化应用"""
        # 创建队列
        self.audio_queue = queue.Queue()
        self.text_queue = queue.Queue()
        self.result_queue = queue.Queue()
        
        # 创建隐藏的主窗口（用于 tkinter 事件循环）
        self.root = tk.Tk()
        self.root.withdraw()  # 隐藏主窗口
        
        # 创建模块
        self.audio_capture = AudioCapture(self.audio_queue)
        self.speech_recognizer = SpeechRecognizer(self.audio_queue, self.text_queue)
        self.translator = Translator(self.text_queue, self.result_queue)
        self.subtitle_window = SubtitleWindow(self.root, on_close_callback=self._on_close)
        
        # 创建系统托盘
        self.system_tray = SystemTray(
            on_show_callback=self._show_subtitle,
            on_hide_callback=self._hide_subtitle,
            on_toggle_callback=self._toggle_recognition,
            on_exit_callback=self._on_close,
            on_mode_callback=self._toggle_mode,
            get_status_callback=self._get_status
        )
        
        # 状态
        self.running = False
        self.show_both = True
        self.subtitle_visible = True
        self.models_loading = True  # 模型正在加载中
        self.models_loaded = False  # 模型加载完成
        
        # 绑定关闭事件
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        
        # 启动结果处理
        self._start_result_handler()
        
        # 启动系统托盘
        self.system_tray.start()
        
        # 显示字幕窗口
        self.subtitle_window.show()
        
        # 在字幕窗口显示加载状态（不自动清除）
        self.subtitle_window.update_subtitle("正在加载模型...", "请稍候，首次加载约需 30 秒", True, auto_clear=False)
        
        # 开始预加载模型
        self._preload_models()
    
    def _preload_models(self):
        """预加载所有模型"""
        log_info("开始预加载模型...")
        
        def load_all():
            # 加载 Whisper 模型
            whisper_success = self.speech_recognizer._load_model()
            
            # 加载翻译模型
            translator_success = self.translator._load_model()
            
            # 完成后更新状态
            self.root.after(0, lambda: self._on_models_loaded(whisper_success and translator_success))
        
        thread = threading.Thread(target=load_all, daemon=True)
        thread.start()
    
    def _on_models_loaded(self, success):
        """模型加载完成回调"""
        self.models_loading = False
        self.models_loaded = success
        
        if success:
            log_info("所有模型加载完成，可以开始识别")
            self.subtitle_window.update_subtitle("模型加载完成!", "点击托盘图标选择「开始识别」", True, auto_clear=False)
            self.system_tray.update_tooltip("实时双语字幕 - 就绪")
        else:
            log_error("模型加载失败")
            self.subtitle_window.update_subtitle("模型加载失败!", "请检查日志文件", True, auto_clear=False)
            self.system_tray.update_tooltip("实时双语字幕 - 加载失败")
        
        # 更新托盘菜单
        self.system_tray._update_menu()
    
    def _get_status(self):
        """获取当前状态"""
        return {
            'is_running': self.running,
            'is_subtitle_visible': self.subtitle_visible,
            'is_bilingual': self.show_both,
            'models_loading': self.models_loading,
            'models_loaded': self.models_loaded
        }
    
    def _toggle_recognition(self):
        """切换识别状态"""
        # 如果模型还没加载完成，不允许操作
        if self.models_loading or not self.models_loaded:
            return
            
        if self.running:
            self._stop_recognition()
        else:
            self._start_recognition()
    
    def _start_recognition(self):
        """开始识别"""
        self.running = True
        self.audio_capture.start()
        self.speech_recognizer.start()
        self.translator.start()
        log_info("识别已开始")
        
        # 自动显示字幕窗口
        if not self.subtitle_visible:
            self._show_subtitle()
        
        # 更新托盘提示
        self.system_tray.update_tooltip("实时双语字幕 - 运行中")
    
    def _stop_recognition(self):
        """停止识别"""
        self.running = False
        self.audio_capture.stop()
        self.speech_recognizer.stop()
        self.translator.stop()
        log_info("识别已停止")
        
        # 更新托盘提示
        self.system_tray.update_tooltip("实时双语字幕 - 已停止")
    
    def _toggle_mode(self):
        """切换显示模式"""
        self.show_both = not self.show_both
        mode = "双语显示" if self.show_both else "仅译文"
        log_info(f"显示模式切换为: {mode}")
    
    def _show_subtitle(self):
        """显示字幕"""
        self.root.after(0, self._do_show_subtitle)
    
    def _do_show_subtitle(self):
        """实际显示字幕"""
        self.subtitle_window.show()
        self.subtitle_visible = True
    
    def _hide_subtitle(self):
        """隐藏字幕"""
        self.root.after(0, self._do_hide_subtitle)
    
    def _do_hide_subtitle(self):
        """实际隐藏字幕"""
        self.subtitle_window.hide()
        self.subtitle_visible = False
    
    def _start_result_handler(self):
        """启动结果处理"""
        def handler():
            try:
                while True:
                    try:
                        result = self.result_queue.get_nowait()
                        original = result['original']
                        translated = result['translated']
                        self.subtitle_window.update_subtitle(
                            original, translated, self.show_both
                        )
                    except queue.Empty:
                        break
            except Exception as e:
                log_warning(f"结果处理错误: {e}")
            
            # 定时调用
            self.root.after(100, handler)
        
        self.root.after(100, handler)
    
    def _on_close(self):
        """关闭应用"""
        log_info("正在关闭应用...")
        self._stop_recognition()
        self.system_tray.stop()
        
        # 确保字幕窗口被销毁
        try:
            self.subtitle_window.destroy()
        except:
            pass
        
        # 销毁主窗口并退出
        try:
            self.root.quit()
            self.root.destroy()
        except:
            pass
        
        # 强制退出进程
        import os
        os._exit(0)
    
    def run(self):
        """运行应用"""
        log_info("实时双语字幕系统启动")
        try:
            self.root.mainloop()
        except KeyboardInterrupt:
            log_info("收到中断信号，正在退出...")
            self._on_close()


def main():
    """主函数"""
    try:
        app = RealtimeSubtitleApp()
        app.run()
    except Exception as e:
        log_error(f"程序异常: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
