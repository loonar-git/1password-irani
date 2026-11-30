using System;
using System.Diagnostics;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using System.Threading.Tasks;

namespace _1PasswordTeste2
{
    class Program
    {
        const string Op = @"c:\Program Files\1Password CLI\op.exe";

        static string LerSegredo(string referencia)
        {
            if (referencia.Contains("\""))
                throw new ArgumentException("Referência inválida");

            var psi = new ProcessStartInfo(Op, "read --no-newline \"" + referencia + "\"")
            {
                RedirectStandardOutput = true,
                RedirectStandardError = true,
                UseShellExecute = false
            };

            using (var p = Process.Start(psi))
            {
                var valor = p.StandardOutput.ReadToEnd();
                var erro = p.StandardError.ReadToEnd();
                p.WaitForExit();
                if (p.ExitCode != 0) throw new InvalidOperationException(erro);
                return valor;
            }
        }

        static void Main(string[] args)
        {

            var usuario = LerSegredo("op://POC/poc-credenciais/username");
            var senha = LerSegredo("op://POC/poc-credenciais/password");
            var token = LerSegredo("op://POC/poc-token-api/credential");



            Console.WriteLine($"ERP_API_TOKEN: {token}");
            Console.WriteLine($"POC_USUARIO: {usuario}");
            Console.WriteLine($"POC_SENHA: {senha}");

        }
    }
}
