using System;
using System.IO;
using System.IO.Compression;
using System.Windows.Forms;
using System.Security.Cryptography;
using System.Diagnostics;
using System.Reflection;
using System.Threading.Tasks;

class Setup : Form {
    const string product = "SUI-Studio-0.10.0";
    static string root = AppDomain.CurrentDomain.BaseDirectory;
    static string payload = Path.Combine(root, product+".zip");

    static void Install(string destination) {
        string expected;
        using(var reader = new StreamReader(Assembly.GetExecutingAssembly().GetManifestResourceStream("sha")))
            expected=reader.ReadToEnd().Trim();
        using(var f = File.OpenRead(payload)) {
            using(var sha=SHA256.Create())
                if(BitConverter.ToString(sha.ComputeHash(f)).Replace("-","")!=expected)
                    throw new IOException("校验失败，请重新取得完整压缩包。");
            f.Position=0;
            if(Directory.Exists(destination)||File.Exists(destination))
                throw new IOException("目标已存在，请选择其他位置。现有程序和工程将保留。");
            var temp=destination+"-"+Guid.NewGuid().ToString("N");
            Directory.CreateDirectory(temp);
            using(var archive=new ZipArchive(f,ZipArchiveMode.Read)) archive.ExtractToDirectory(temp);
            Directory.Move(temp,destination);
        }
    }
    public Setup() {
        Text="SUI Song Studio  ·  本地试用版";
        Width=540;Height=210;
        StartPosition=FormStartPosition.CenterScreen;
        FormBorderStyle=FormBorderStyle.FixedDialog;
        MaximizeBox=false;
        var status=new Label{Left=22,Top=20,Width=482,Height=94,Text="选择父文件夹，将在其中新建 "+product+"。\n\n预留 1.5 GB 空间。无需管理员权限，无需联网。\n移除时删除程序文件夹即可，工程保留在用户数据目录。"};
        var button=new Button{Left=322,Top=117,Width=175,Height=32,Text="选择位置并安装"};
        Controls.Add(status);Controls.Add(button);
        bool finished=false;
        FormClosing+=(s,e)=>{if(!button.Enabled)e.Cancel=true;};
        button.Click+=async delegate {
            if(finished){Close();return;}
            using(var dialog=new FolderBrowserDialog()) {
                dialog.SelectedPath=Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
                if(dialog.ShowDialog()!=DialogResult.OK)return;
                var target=Path.Combine(dialog.SelectedPath,product);
                button.Enabled=false;
                status.Text="正在校验并解压，请稍候…";
                try {
                    await Task.Run(()=>Install(target));
                    finished=true;
                    status.Text="安装完成，打开文件夹后双击 "+product+".exe 即可开始制作。\n\n"+target;
                    button.Text="完成";
                    Process.Start("explorer.exe","\""+target+"\"");
                } catch(Exception e){status.Text=e.Message;}
                finally {button.Enabled=true;}
            }
        };
    }
    [STAThread] static int Main(string[] args) {
        if(args.Length==2 && args[0]=="--test-extract") {
            try {Install(Path.GetFullPath(args[1]));return 0;} catch {return 1;}
        }
        Application.EnableVisualStyles();
        Application.Run(new Setup());
        return 0;
    }
}

