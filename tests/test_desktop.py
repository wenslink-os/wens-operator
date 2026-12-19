import io
import os
import shutil
import unittest
from unittest.mock import Mock
from operator_core.core import OperatorError
from operator_core.native import NativeButton, NativeState
from operator_core.desktop import DesktopOperator, Frame, Window, Word, WindowsBackend, find_label, parse_tsv, ocr_png, same_window, select_hosted_calculator, input_allowed, CALCULATOR_PACKAGE

WINDOW = Window(1, 10, "Untitled - Notepad", "notepad.exe", (100, 50, 600, 500))
LINE = ("1","1","1","1")
def frame(words, win=WINDOW, digest="one", native=NativeState()):
    return Frame(win,digest,tuple(Word(t,(x,10,x+20,30),LINE) for t,x in words),native)
def backend(*frames):
    b=Mock()
    b.observe.side_effect=frames
    return b

class DesktopTests(unittest.TestCase):
    def test_multiword(self):
        self.assertEqual(find_label(frame([("Save",10),("As",35)]).words,"save as"),[(10,10,55,30)])
    def test_no_cross_line(self):
        words=(Word("Save",(0,0,10,10),LINE),Word("As",(0,20,10,30),("1","1","1","2")))
        self.assertEqual(find_label(words,"save as"),[])
    def test_ambiguous(self):
        b=backend(frame([("Save",10),("Save",50)]))
        with self.assertRaises(OperatorError): DesktopOperator(b).perform("click","Save",approved=True)
        b.click.assert_not_called()
    def test_preview_no_click(self):
        b=backend(frame([("Save",10)]))
        self.assertEqual(DesktopOperator(b).perform("click","Save")["status"],"preview")
        b.click.assert_not_called()
    def test_click_stable_coordinates(self):
        f=frame([("Save",10)])
        b=backend(f,f)
        r=DesktopOperator(b).perform("click","Save",approved=True)
        self.assertEqual(r["status"],"dispatched"); b.click.assert_called_once_with(WINDOW,120,70)
    def test_recovery_moved_label(self):
        f1=frame([("Save",10)]); f2=frame([("Save",50)])
        b=backend(f1,f2,f2)
        r=DesktopOperator(b).perform("click","Save",approved=True)
        self.assertEqual(r["evidence"]["reobservations"],1); b.click.assert_called_once_with(WINDOW,160,70)
    def test_unstable_cancelled(self):
        b=backend(frame([("Save",10)]),frame([("Save",30)]),frame([("Save",50)]))
        with self.assertRaises(OperatorError): DesktopOperator(b).perform("click","Save",approved=True)
        b.click.assert_not_called()
    def test_wrong_window_never_dispatch(self):
        changed=Window(2,10,WINDOW.title,WINDOW.executable,WINDOW.bounds)
        b=backend(frame([("Save",10)]),frame([("Save",10)],changed))
        with self.assertRaises(OperatorError): DesktopOperator(b).perform("click","Save",approved=True)
        b.click.assert_not_called()
    def test_wrong_app_never_dispatch(self):
        changed=Window(1,10,"Terminal","powershell.exe",WINDOW.bounds)
        b=backend(frame([("Save",10)],changed))
        with self.assertRaises(OperatorError): DesktopOperator(b).perform("click","Save",approved=True)
        b.click.assert_not_called()
    def test_expected_already_present(self):
        b=backend(frame([("Save",10),("Done",50)]))
        with self.assertRaises(OperatorError): DesktopOperator(b).perform("click","Save","Done",True)
        b.click.assert_not_called()
    def test_verified_new_label(self):
        f=frame([("Save",10)])
        b=backend(f,f,frame([("Done",50)],digest="two"))
        r=DesktopOperator(b,sleep=lambda _:None).perform("click","Save","Done",True)
        self.assertEqual(r["status"],"verified"); self.assertEqual(r["evidence"]["after_sha256"],"two")
        b.click.assert_called_once()
    def test_postcondition_observation_exception_is_recorded_without_retry(self):
        f=frame([("Save",10)])
        b=backend(f,f,RuntimeError("private detail"))
        result=DesktopOperator(b,sleep=lambda _:None).perform("click","Save","Done",True)
        self.assertEqual(result["status"],"uncertain")
        self.assertEqual(result["evidence"]["proof"],"observation_failed")
        self.assertEqual(result["evidence"]["error"],"RuntimeError")
        self.assertFalse(result["evidence"]["retry"])
        self.assertNotIn("private detail",str(result))
        self.assertEqual(b.observe.call_count,3)
        b.click.assert_called_once()
    def test_missing_postcondition_no_retry(self):
        f=frame([("Save",10)])
        b=backend(f,f,f,f,f)
        self.assertEqual(DesktopOperator(b,sleep=lambda _:None).perform("click","Save","Done",True)["status"],"uncertain")
        b.click.assert_called_once()
    def test_dispatch_exception_no_retry(self):
        f=frame([("Save",10)])
        b=backend(f,f); b.click.side_effect=RuntimeError("interrupted")
        self.assertEqual(DesktopOperator(b).perform("click","Save",approved=True)["status"],"uncertain")
        b.click.assert_called_once()
    def test_typing_with_new_visible_text(self):
        f=frame([]); b=backend(f,f,frame([("Hello",10)],digest="new"))
        self.assertEqual(DesktopOperator(b,sleep=lambda _:None).perform("type","Hello","Hello",True)["status"],"verified")
        b.type_text.assert_called_once_with(WINDOW,"Hello")
    def test_typing_refuses_controls(self):
        b=backend()
        with self.assertRaises(OperatorError): DesktopOperator(b).perform("type","Hello\n",approved=True)
        b.observe.assert_not_called()
    def test_ocr_confidence(self):
        tsv="level\tpage_num\tblock_num\tpar_num\tline_num\tleft\ttop\twidth\theight\tconf\ttext\n5\t1\t1\t1\t1\t10\t10\t20\t20\t96\tSave\n5\t1\t1\t1\t1\t30\t10\t20\t20\t12\tNoise\n"
        self.assertEqual([w.text for w in parse_tsv(tsv)],["Save"])
    def test_quotes_do_not_merge_tsv_rows(self):
        header="level\tpage_num\tblock_num\tpar_num\tline_num\tleft\ttop\twidth\theight\tconf\ttext\n"
        rows='5\t1\t1\t1\t1\t10\t10\t20\t20\t96\t"Default\n5\t1\t1\t1\t1\t40\t10\t20\t20\t95\tinput"\n'
        self.assertEqual([w.text for w in parse_tsv(header+rows)],['"Default','input"'])
    def test_dirty_title_allowed_only_after_input(self):
        dirty=Window(1,10,"*Untitled - Notepad","notepad.exe",WINDOW.bounds)
        self.assertFalse(same_window(WINDOW,dirty))
        self.assertTrue(same_window(WINDOW,dirty,allow_dirty=True))
        different=Window(1,10,"*Other - Notepad","notepad.exe",WINDOW.bounds)
        self.assertFalse(same_window(WINDOW,different,allow_dirty=True))
        different_handle=Window(2,10,dirty.title,dirty.executable,dirty.bounds)
        self.assertFalse(same_window(WINDOW,different_handle,allow_dirty=True))

    def test_native_type_continues_only_with_dirty_title(self):
        dirty=Window(1,10,"*Untitled - Notepad","notepad.exe",WINDOW.bounds)
        backend=WindowsBackend.__new__(WindowsBackend)
        backend.current=Mock(side_effect=[WINDOW,WINDOW,dirty,dirty,dirty])
        backend.pointer=Mock()
        backend.keyboard_focus=Mock(return_value=(11,12,10))
        backend.type_text(WINDOW,"abc")
        self.assertEqual([call.args[0] for call in backend.pointer.write.call_args_list],list("abc"))

    def test_native_type_stops_on_different_document(self):
        other=Window(1,10,"Other - Notepad","notepad.exe",WINDOW.bounds)
        backend=WindowsBackend.__new__(WindowsBackend)
        backend.current=Mock(side_effect=[WINDOW,WINDOW,other])
        backend.pointer=Mock()
        backend.keyboard_focus=Mock(return_value=(11,12,10))
        with self.assertRaises(OperatorError): backend.type_text(WINDOW,"abc")
        backend.pointer.write.assert_called_once_with("a",interval=0.02)

    def test_postcondition_accepts_dirty_title(self):
        dirty=Window(1,10,"*Untitled - Notepad","notepad.exe",WINDOW.bounds)
        f=frame([]); b=backend(f,f,frame([("Hello",10)],win=dirty,digest="new"))
        self.assertEqual(DesktopOperator(b,sleep=lambda _:None).perform("type","Hello","Hello",True)["status"],"verified")

    def test_hosted_calculator_requires_exact_package(self):
        self.assertEqual(select_hosted_calculator([(90,CALCULATOR_PACKAGE)]),(90,CALCULATOR_PACKAGE))
        self.assertEqual(select_hosted_calculator([(90,"Other.App_123")]),(None,None))
        self.assertEqual(select_hosted_calculator([(90,None)]),(None,None))
        self.assertEqual(select_hosted_calculator([(90,CALCULATOR_PACKAGE),(91,None)]),(None,None))

    def test_host_title_alone_never_grants_input(self):
        fake=Window(3,20,"Calculator","applicationframehost.exe",WINDOW.bounds)
        self.assertFalse(input_allowed(fake))
        b=backend(frame([("7",10)],fake))
        with self.assertRaises(OperatorError): DesktopOperator(b).perform("click","7",approved=True)
        b.click.assert_not_called()

    def test_hosted_calculator_package_dispatch(self):
        verified=Window(3,20,"Calculator","applicationframehost.exe",WINDOW.bounds,90,CALCULATOR_PACKAGE)
        native=NativeState("observed",(NativeButton("7","num7Button",(10,10,30,30),90),),"0")
        b=backend(frame([],verified,native=native),frame([],verified,native=native))
        result=DesktopOperator(b).perform("click","7",approved=True)
        self.assertEqual(result["status"],"dispatched")
        self.assertEqual(result["evidence"]["hosted_package"],CALCULATOR_PACKAGE)
        b.click.assert_called_once()

    def test_hosted_process_change_cancels(self):
        first=Window(3,20,"Calculator","applicationframehost.exe",WINDOW.bounds,90,CALCULATOR_PACKAGE)
        second=Window(3,20,"Calculator","applicationframehost.exe",WINDOW.bounds,91,CALCULATOR_PACKAGE)
        self.assertFalse(same_window(first,second,allow_dirty=True))
        native=NativeState("observed",(NativeButton("7","num7Button",(10,10,30,30),90),),"0")
        b=backend(frame([],first,native=native),frame([],second,native=native))
        with self.assertRaises(OperatorError): DesktopOperator(b).perform("click","7",approved=True)
        b.click.assert_not_called()

    def test_numeric_display_verified_not_keypad(self):
        win=Window(3,20,"Calculator","applicationframehost.exe",WINDOW.bounds,90,CALCULATOR_PACKAGE)
        button=NativeButton("7","num7Button",(10,10,30,30),90)
        before=frame([("7",10)],win,native=NativeState("observed",(button,),"0"))
        after=frame([("7",10)],win,digest="new",native=NativeState("observed",(button,),"7"))
        b=backend(before,before,after)
        result=DesktopOperator(b,sleep=lambda _:None).perform("click","7","7",True)
        self.assertEqual(result["status"],"verified")
        self.assertEqual(result["evidence"]["proof"],"new_native_calculator_display")
        b.click.assert_called_once_with(win,120,70)

    def test_numeric_requires_display_baseline(self):
        win=Window(3,20,"Calculator","applicationframehost.exe",WINDOW.bounds,90,CALCULATOR_PACKAGE)
        button=NativeButton("7","num7Button",(10,10,30,30),90)
        b=backend(frame([],win,native=NativeState("observed",(button,),None)))
        with self.assertRaises(OperatorError): DesktopOperator(b).perform("click","7","7",True)
        b.click.assert_not_called()

    def test_numeric_refuses_ocr_only(self):
        win=Window(3,20,"Calculator","applicationframehost.exe",WINDOW.bounds,90,CALCULATOR_PACKAGE)
        b=backend(frame([("7",10)],win))
        with self.assertRaises(OperatorError): DesktopOperator(b).perform("click","7",approved=True)
        b.click.assert_not_called()

    def test_duplicate_native_digit_refused(self):
        win=Window(3,20,"Calculator","applicationframehost.exe",WINDOW.bounds,90,CALCULATOR_PACKAGE)
        button=NativeButton("7","num7Button",(10,10,30,30),90)
        b=backend(frame([],win,native=NativeState("observed",(button,button),"0")))
        with self.assertRaises(OperatorError): DesktopOperator(b).perform("click","7",approved=True)
        b.click.assert_not_called()

    @unittest.skipUnless(shutil.which("tesseract"),"Optional Tesseract not installed")
    def test_real_ocr(self):
        try:
            from PIL import Image, ImageDraw, ImageFont
        except ImportError: self.skipTest("Optional Pillow not installed")
        font=None
        for font_path in ("DejaVuSans.ttf", os.path.join(os.environ.get("WINDIR",r"C:\Windows"),"Fonts","arial.ttf")):
            try:
                font=ImageFont.truetype(font_path,48)
                break
            except OSError:
                pass
        if font is None: self.skipTest("Test font unavailable")
        image=Image.new("RGB",(800,200),"white")
        ImageDraw.Draw(image).text((30,50),"Verified Operator",font=font,fill="black")
        out=io.BytesIO(); image.save(out,format="PNG")
        words=ocr_png(out.getvalue(),"tesseract")
        self.assertEqual(len(find_label(words,"Verified Operator")),1)

if __name__=="__main__": unittest.main()
