param($dir)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[void][Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
[void][Windows.Graphics.Imaging.BitmapDecoder,Windows.Foundation,ContentType=WindowsRuntime]
[void][Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime]
$as=([System.WindowsRuntimeSystemExtensions].GetMethods()|?{$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'})[0]
function Wait-Op($o,$t){$k=$as.MakeGenericMethod($t).Invoke($null,@($o));[void]$k.Wait(-1);$k.Result}
[void][Windows.Globalization.Language,Windows.Globalization,ContentType=WindowsRuntime]
$e=[Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage([Windows.Globalization.Language]::new('en-GB')); if(!$e){throw 'no engine'}
foreach($f in Get-ChildItem $dir -Filter *.png){
 $o=$f.FullName -replace 'png$','txt'; if(Test-Path $o){continue}
 $file=Wait-Op ([Windows.Storage.StorageFile]::GetFileFromPathAsync($f.FullName)) ([Windows.Storage.StorageFile])
 $st=Wait-Op ($file.OpenAsync('Read')) ([Windows.Storage.Streams.IRandomAccessStream])
 $dec=Wait-Op ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($st)) ([Windows.Graphics.Imaging.BitmapDecoder])
 $bmp=Wait-Op ($dec.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
 $r=Wait-Op ($e.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult])
 $out=foreach($l in $r.Lines){foreach($w in $l.Words){$b=$w.BoundingRect;"$([int]$b.X)`t$([int]$b.Y)`t$([int]$b.Width)`t$([int]$b.Height)`t$($w.Text)"}}
 [IO.File]::WriteAllLines($o,[string[]]$out); $st.Dispose();$bmp.Dispose()
}
