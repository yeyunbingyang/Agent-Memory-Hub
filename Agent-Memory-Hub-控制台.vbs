' Zero-black-window launcher for Agent Memory Hub via Project Control (Tauri 2)
' Pure ASCII to avoid Windows Script Host (wscript.exe) UTF-8 codepage errors (800A0408).
Option Explicit
Dim fso, shell, projDir, localExe, sharedExe, exePath
Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")

projDir = fso.GetParentFolderName(WScript.ScriptFullName)
localExe = fso.BuildPath(projDir, "bin\project-control.exe")
sharedExe = "X:\Resources\project-control\runtime\dist\project-control.exe"

If fso.FileExists(localExe) Then
    exePath = localExe
ElseIf fso.FileExists(sharedExe) Then
    exePath = sharedExe
Else
    MsgBox "project-control.exe not found." & vbCrLf & vbCrLf & "Please build it once by running:" & vbCrLf & "X:\Resources\project-control\scripts\build-exe.bat", 48, "Agent Memory Hub Control"
    WScript.Quit 1
End If

shell.Run """" & exePath & """ --project """ & projDir & """", 1, False
